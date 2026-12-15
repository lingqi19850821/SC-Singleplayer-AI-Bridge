"""Development event recorder. Fixed native stream only; no public raw memory API.

Runs independently of model requests. Capacity, polling and batch size are
explicit development settings. A full ring or lifecycle break is visible;
there is no silent eviction, automatic game pause or text-content deduplication.
"""
import argparse
import ctypes as C
from dataclasses import asdict
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import struct
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.stage3_client import MailboxBusyError
from tools.stage4_client import Client,EventAcknowledgerActiveError
from tools.stage4_event_journal import Event,Journal

HEADER_FIELDS='''magic version header_bytes slot_bytes record_bytes capacity epoch text_bytes
record_text_offset slot_commit_offset slot_hash_offset reserved0 write_seq ack_seq
write_meta ack_meta flags lost rejected_full rejected_oversize rejected_epoch rejected_argument
published acked invalid_events last_error reserved1 reserved2 reserved3 reserved4'''.split()
ACK_SEQ_OFFSET=HEADER_FIELDS.index('ack_seq')*4
ACK_META_OFFSET=HEADER_FIELDS.index('ack_meta')*4
ACKED_OFFSET=HEADER_FIELDS.index('acked')*4

def record_hash(data):
    value=2166136261
    for byte in data:value=((value^byte)*16777619)&0xffffffff
    return value

def decode_slot(raw,sequence,epoch):
    if len(raw)!=260:raise ValueError('event slot size mismatch')
    commit,checksum=struct.unpack_from('<II',raw)
    ep,seq,tick,kind,x,y,color,n=struct.unpack_from('<IIIIiiII',raw,8)
    if commit!=sequence or seq!=sequence or ep!=epoch or n>218:
        raise ValueError('event slot is inconsistent')
    record=raw[8:]
    if record_hash(record[:32]+record[32:32+n])!=checksum:
        raise ValueError('event slot checksum mismatch')
    return Event(seq,ep,tick,kind,x,y,color,record[32:32+n],n)

class StreamReader:
    def __init__(self,client,generation,*,acknowledger=False):
        if type(acknowledger) is not bool:raise ValueError('acknowledger must be boolean')
        self.client=client;self.generation=generation
        self._ack_lease=None;self._ack_thread=None;self._closed=False
        s=client.peek()
        self.address=s['events_address'];self.capacity=s['events_capacity']
        self.epoch=s['events_epoch'];self.bytes=s['events_bytes']
        if not 0<self.address<2**32 or not self.capacity or self.bytes!=120+260*self.capacity or self.address+self.bytes>2**32:raise ValueError('event allocation mismatch')
        if acknowledger:
            try:self._acquire_ack_lease()
            except BaseException:
                self.close();raise

    def _verify_binding(self,*,include_bytes=False):
        s=self.client.peek()
        current=(s['events_generation'],s['events_address'],s['events_capacity'],s['events_epoch'])
        expected=(self.generation,self.address,self.capacity,self.epoch)
        if include_bytes:current=current+(s['events_bytes'],);expected=expected+(self.bytes,)
        if current!=expected:raise ValueError('capture generation changed; stop this recorder')

    def _validate_header(self,h):
        if (h['magic'],h['version'],h['header_bytes'],h['slot_bytes'],h['record_bytes'],
            h['capacity'],h['epoch'],h['text_bytes'],h['record_text_offset'],
            h['slot_commit_offset'],h['slot_hash_offset'])!=(
            0x34564553,1,120,260,252,self.capacity,self.epoch,218,32,0,4):
            raise ValueError('unsupported event header')
        if not 1<=h['ack_seq']<=h['write_seq']<=0xffffffff or h['write_seq']-h['ack_seq']>self.capacity:
            raise ValueError('inconsistent event sequence window')
        if h['flags']&~7:
            raise ValueError('unknown event fault flag')

    def header(self):
        self._verify_binding()
        for _ in range(16):
            a=dict(zip(HEADER_FIELDS,struct.unpack('<30I',self.client.reader.read(self.address,120))))
            if a['write_meta']&1 or a['ack_meta']&1:continue
            b=dict(zip(HEADER_FIELDS,struct.unpack('<30I',self.client.reader.read(self.address,120))))
            if a['write_meta']!=b['write_meta'] or a['ack_meta']!=b['ack_meta']:continue
            self._validate_header(b)
            return b
        raise MailboxBusyError('event status changed during bounded snapshot')

    def _acquire_ack_lease(self):
        if self._closed:
            raise RuntimeError('event acknowledger closed')
        if self._ack_lease is not None:
            if self._ack_thread != threading.get_ident():
                raise RuntimeError('event acknowledger is owned by another thread')
            return
        self._verify_binding(include_bytes=True)
        self._ack_lease = self.client._open_event_ack_lease()
        self._ack_thread = threading.get_ident()
        try:
            self._recover_interrupted_ack()
        except BaseException:
            self.close()
            raise

    def _recover_interrupted_ack(self):
        self._verify_binding(include_bytes=True)
        for _ in range(16):
            a=dict(zip(HEADER_FIELDS,struct.unpack('<30I',self.client.reader.read(self.address,120))))
            if a['write_meta']&1:continue
            b=dict(zip(HEADER_FIELDS,struct.unpack('<30I',self.client.reader.read(self.address,120))))
            if b['write_meta']&1 or a['write_meta']!=b['write_meta']:continue
            self._validate_header(b)
            if b['ack_meta']&1 or b['acked']!=b['ack_seq']-1:
                self._commit_ack(b, b['ack_seq'])
            return
        raise MailboxBusyError('event status changed during bounded snapshot')

    def _commit_ack(self, header, next_sequence):
        """Publish only the fixed acknowledgement fields of the bound ring."""
        if self._ack_lease is None or self._ack_thread != threading.get_ident():
            raise RuntimeError('event acknowledger lease not held')
        self._verify_binding(include_bytes=True)
        ack_meta = header['ack_meta']
        if ack_meta & 1:
            # Recover only the sequence already present after an interrupted write.
            if next_sequence != header['ack_seq']:
                raise ValueError('cannot advance an interrupted event acknowledgement')
            updates = ()
        else:
            updates = ((ACK_META_OFFSET, (ack_meta+1)&0xffffffff),)
            ack_meta += 1
            if next_sequence != header['ack_seq']:
                updates += ((ACK_SEQ_OFFSET, next_sequence),)
        updates += ((ACKED_OFFSET, next_sequence-1), (ACK_META_OFFSET, (ack_meta+1)&0xffffffff))
        for offset, value in updates:
            data = C.create_string_buffer(struct.pack('<I', value))
            written = C.c_size_t()
            if (not self.client.api.k.WriteProcessMemory(
                    self.client.writer, self.address+offset, data, 4, C.byref(written))
                    or written.value != 4):
                raise self.client.api.failure('event acknowledgement write', received=written.value, expected=4)

    def read_batch(self,limit):
        if type(limit) is not int or not 1<=limit<=self.capacity:raise ValueError('explicit bounded batch limit required')
        h=self.header();events=[]
        end=min(h['write_seq'],h['ack_seq']+limit)
        for seq in range(h['ack_seq'],end):
            address=self.address+120+((seq-1)%self.capacity)*260
            raw=self.client.reader.read(address,260)
            event=decode_slot(raw,seq,self.epoch)
            if struct.unpack('<I',self.client.reader.read(address,4))[0]!=seq:
                raise ValueError('event changed while unacknowledged')
            events.append(event)
        return h,events

    def acknowledge(self,next_sequence):
        if type(next_sequence) is not int or not 1<=next_sequence<=0xffffffff:
            raise ValueError('event acknowledge sequence invalid')
        self._acquire_ack_lease()
        h=self.header()
        if not h['ack_seq']<=next_sequence<=h['write_seq']:
            raise ValueError('event acknowledge range invalid')
        if next_sequence==h['ack_seq']:return
        for seq in range(h['ack_seq'],next_sequence):
            address=self.address+120+((seq-1)%self.capacity)*260
            decode_slot(self.client.reader.read(address,260),seq,self.epoch)
            if struct.unpack('<I',self.client.reader.read(address,4))[0]!=seq:
                raise ValueError('event changed while unacknowledged')
        self._commit_ack(h, next_sequence)

    def close(self):
        handle = self._ack_lease
        if handle is not None and self._ack_thread != threading.get_ident():
            raise RuntimeError('event acknowledger is owned by another thread')
        self._ack_lease = None
        self._ack_thread = None
        self._closed = True
        if handle is not None:
            self.client._close_event_ack_lease(handle)

def write_status(path,value):
    value['updated_utc']=datetime.now(timezone.utc).isoformat()
    tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value,indent=2)+'\n',encoding='utf8');tmp.replace(path)

def main(*,client_factory=Client,evidence_stage='stage4',evidence_root=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pid',type=int,required=True);p.add_argument('--capacity',type=int,required=True)
    p.add_argument('--batch-limit',type=int,required=True);p.add_argument('--poll-ms',type=int,required=True)
    p.add_argument('--journal',type=Path,required=True);p.add_argument('--status-file',type=Path,required=True)
    p.add_argument('--stop-file',type=Path,required=True)
    p.add_argument('--resume-run',type=int);p.add_argument('--attach-generation',type=int)
    p.add_argument('--drain-only',action='store_true');a=p.parse_args()
    api_dir = Path(__file__).resolve().parents[1]
    root = (Path(evidence_root) if evidence_root is not None else
            api_dir / ('evidence/' + evidence_stage)).resolve()
    if not root.is_relative_to((api_dir / 'evidence').resolve()):
        # The public Host keeps each run in its state directory, outside the API.
        state = Path(os.environ.get('SCAPI_STATE_ROOT', ''))
        if (evidence_root is None or not Path(evidence_root).is_absolute() or
                not state.is_absolute() or root.parent != state.resolve() / 'evidence' / 'player-sessions'):
            raise ValueError('collector root must be API-local evidence or a configured Host session')
    for path in (a.journal,a.status_file,a.stop_file):path.resolve().relative_to(root)
    if not 1<=a.batch_limit<=a.capacity or not 1<=a.poll_ms<2**31:raise ValueError('explicit valid development settings required')
    if (a.resume_run is None)!=(a.attach_generation is None) or a.drain_only and a.resume_run is None:
        raise ValueError('resume needs both run and generation; drain-only needs a retained run')
    if a.stop_file.exists() or a.status_file.exists():raise ValueError('choose unused status/stop paths')
    status={'at_utc':datetime.now(timezone.utc).isoformat(),'developer_only':True,'running':False,
            'settings':{'capacity':a.capacity,'batch_limit':a.batch_limit,'poll_ms':a.poll_ms},
            'journal':str(a.journal.resolve()),'text_events':0,'attack_events':0,'research_events':0,'upgrade_events':0,'busy_polls':0}
    c=None;reader=None;journal=None;run=None;failure=None
    started_capture=False;owns_capture=False
    try:
        c=client_factory(a.pid);status['process']=c.process
        if a.resume_run is None:
            reply=c.request('capture-start',a.capacity)
            if reply['result']!='ok':raise ValueError('capture start rejected: '+reply['result'])
            started_capture=True
        s=c.peek();reader=StreamReader(c,s['events_generation'])
        if a.resume_run is not None and (reader.generation!=a.attach_generation or reader.capacity!=a.capacity):
            raise ValueError('retained capture identity does not match')
        if a.resume_run is not None:
            journal=Journal(a.journal)
            persisted=journal.status(a.resume_run)
            if persisted.epoch!=reader.epoch or persisted.closed_ns is not None:
                raise ValueError('retained journal run does not match open capture')
        try:
            reader._acquire_ack_lease()
        except EventAcknowledgerActiveError:
            started_capture=False
            raise
        owns_capture=True
        if journal is None:
            journal=Journal(a.journal)
        run=journal.start_run(reader.epoch) if a.resume_run is None else a.resume_run
        known_head=journal.status(run).last_sequence
        status.update(running=True,run_id=run,capture_generation=reader.generation)
        c.api.k.GetTickCount64.argtypes=[];c.api.k.GetTickCount64.restype=C.c_ulonglong
        status['persist_latency_ms']={'samples':0,'total':0,'max':0}
        write_status(a.status_file,status)
        last_fault=None
        while not a.stop_file.exists():
            try:
                header,events=reader.read_batch(a.batch_limit)
                fault=(header['flags'],header['lost'])
                if events or fault!=last_fault:
                    result=journal.append(run,events,overflow=bool(header['flags']&1),lost=header['lost'],ack=reader.acknowledge)
                    status.update(native_status=reader.header(),persisted=asdict(journal.status(run)),last_batch=asdict(result))
                    # A previous append may have committed before a busy ack.
                    # Replay is then all duplicates but still new to these
                    # in-memory counters. Count the persisted head once.
                    if any(e.sequence>known_head for e in events):
                        status['text_events']+=sum(e.type==1 and e.sequence>known_head for e in events)
                        status['attack_events']+=sum(e.type in (2,20,21) and e.sequence>known_head for e in events)
                        status['research_events']+=sum(e.type==6 and e.sequence>known_head for e in events)
                        status['upgrade_events']+=sum(e.type==7 and e.sequence>known_head for e in events)
                        now_ms=c.api.k.GetTickCount64()&0xffffffff
                        for e in events:
                            if e.sequence>known_head:
                                elapsed=(now_ms-e.observed_tick)&0xffffffff
                                stat=status['persist_latency_ms'];stat['samples']+=1;stat['total']+=elapsed
                                stat['max']=max(stat['max'],elapsed)
                    known_head=status['persisted']['last_sequence'];last_fault=fault
                    write_status(a.status_file,status)
                if header['flags']&6 and not a.drain_only:raise ValueError('native stream invalidated; explicit recovery required')
                if a.drain_only and not events:break
            except MailboxBusyError:
                status['busy_polls']+=1
            time.sleep(a.poll_ms/1000)
    except BaseException as exc:
        failure=type(exc).__name__+': '+str(exc);status['error']=failure
    finally:
        if c:
            try:
                if started_capture or owns_capture:
                    if c.peek()['state'] in (1,2):raise ValueError('mailbox in flight; cleanup outcome requires inspection')
                    stopped=c.request('capture-stop');status['capture_stop_result']=stopped['result']
                    if reader and journal and run and not failure:
                        while True:
                            header,events=reader.read_batch(a.batch_limit)
                            if not events:break
                            journal.append(run,events,overflow=bool(header['flags']&1),lost=header['lost'],ack=reader.acknowledge)
                        status.update(native_status=reader.header(),persisted=asdict(journal.status(run)))
            except BaseException as exc:status['cleanup_error']=type(exc).__name__+': '+str(exc)
            finally:
                if reader:
                    try:reader.close()
                    except BaseException as exc:
                        if not status.get('cleanup_error'):
                            status['cleanup_error']=type(exc).__name__+': '+str(exc)
            c.close()
        if journal:
            if run and not failure and not status.get('cleanup_error'):
                journal.finish_run(run)
                status['persisted']=asdict(journal.status(run))
            journal.close()
        status.update(running=False,finished_utc=datetime.now(timezone.utc).isoformat())
        write_status(a.status_file,status)
    print(json.dumps(status))
    return 1 if failure or status.get('cleanup_error') else 0

if __name__=='__main__':raise SystemExit(main())

import os
import queue
import signal
import subprocess
import threading
import time

from . import db,media

WORKER=None
RESULTS=queue.Queue()

def shutdown():
    global WORKER
    worker=WORKER
    WORKER=None
    if worker and worker.poll() is None:
        os.killpg(worker.pid,signal.SIGTERM)
        try:worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(worker.pid,signal.SIGKILL)
            worker.wait()

def start():
    global WORKER,RESULTS
    if WORKER is not None and WORKER.poll() is None:return
    import json
    RESULTS=queue.Queue()
    target=RESULTS
    env={k:v for k,v in os.environ.items() if k!='ANTHROPIC_API_KEY'}
    env.setdefault('OMP_NUM_THREADS','8')
    env.setdefault('MKL_NUM_THREADS','8')
    env.setdefault('PYTORCH_CUDA_ALLOC_CONF','expandable_segments:True')
    WORKER=subprocess.Popen([env['WAN_PYTHON'],'-u',str(db.ROOT/'workers/wan/worker.py')],
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,env=env,cwd=env['WAN_REPO'],
                            stderr=None,start_new_session=True,text=True)
    worker=WORKER
    def read():
        for line in worker.stdout:
            if not line.startswith('PM '):continue
            try:target.put(json.loads(line[3:]))
            except json.JSONDecodeError:continue
        target.put({'kind':'exit'})
    threading.Thread(target=read,daemon=True).start()

def generate(p,scene,output,cancel,progress):
    import json
    wd=media.project_dir(p)
    figure=next((f['asset'] for f in p['paper']['figures'] if f['id']==scene['figure']),None)
    tmp=output.with_name('.'+output.name)
    payload={k:scene[k] for k in ('prompt','seed','steps','size','frames')}
    if not payload['prompt'].strip():
        raise ValueError('Enter an illustrative Wan prompt before generating this scene.')
    payload.update(image=str(wd/figure) if figure else None,output=str(tmp))
    try:
        start()
        item=json.dumps(payload)+'\n'
        try:
            WORKER.stdin.write(item)
            WORKER.stdin.flush()
        except BrokenPipeError:
            shutdown()
            start()
            WORKER.stdin.write(item)
            WORKER.stdin.flush()
        deadline=time.monotonic()+1800
        while True:
            if cancel.is_set():
                shutdown()
                raise media.Cancelled()
            if time.monotonic()>deadline:
                shutdown()
                raise ValueError('Wan generation timed out.')
            try:item=RESULTS.get(timeout=.4)
            except queue.Empty:continue
            if item['kind']=='progress':progress(item['value'])
            elif item['kind']=='done':
                tmp.replace(output)
                return
            elif item['kind'] in ('error','exit'):
                message=item.get('message','The Wan worker exited. Check its GPU allocation, environment, and logs.')
                shutdown()
                raise ValueError(message)
    finally:
        tmp.unlink(missing_ok=True)

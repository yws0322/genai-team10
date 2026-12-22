"""Stdin/stdout worker around the official Wan2.2 TI2V pipeline."""
from importlib.machinery import ModuleSpec
from importlib.util import module_from_spec
from pathlib import Path
import json
import os
import select
import sys
import traceback

def send(kind,**kw):
    print('PM '+json.dumps(dict(kind=kind,**kw)),flush=True)

def main():
    if os.getenv('PM_GPU_ASSIGNED')!='1' or not os.getenv('CUDA_VISIBLE_DEVICES'):
        raise RuntimeError('Set a reserved CUDA device before running Wan.')
    # Load the upstream TI2V module without importing the optional speech
    # and character animation stacks from Wan's top-level __init__.
    source=Path(os.environ['WAN_REPO']).resolve()/'wan'
    if not (source/'textimage2video.py').is_file():
        raise RuntimeError('WAN_REPO does not contain Wan2.2 TI2V.')
    spec=ModuleSpec('wan',loader=None,is_package=True)
    spec.submodule_search_locations=[str(source)]
    sys.modules['wan']=module_from_spec(spec)
    import torch
    from PIL import Image
    from tqdm import tqdm
    import wan.textimage2video as ti
    from wan.configs import WAN_CONFIGS,SIZE_CONFIGS,MAX_AREA_CONFIGS,SUPPORTED_SIZES
    from wan.utils.utils import save_video
    if not torch.cuda.is_available() or torch.cuda.get_device_properties(0).total_memory<23*1024**3:
        send('error',message='Wan TI2V requires a CUDA GPU in the 24 GB class or larger.')
        return
    if torch.cuda.mem_get_info()[0] < 22*1024**3:
        send('error',message='The assigned GPU is currently occupied. Try again when the card is free.')
        return
    cfg=WAN_CONFIGS['ti2v-5B']
    pipeline=None
    idle_seconds=max(10,int(os.getenv('PM_WAN_IDLE_SECONDS','90')))
    send('progress',value=1)
    while select.select([sys.stdin],[],[],idle_seconds)[0]:
        line=sys.stdin.readline()
        if not line:
            return
        try:
            req=json.loads(line)
            size=req['size']
            assert size in SUPPORTED_SIZES['ti2v-5B'] and req['frames']%4==1
            if pipeline is None:
                pipeline=ti.WanTI2V(config=cfg,checkpoint_dir=os.environ['WAN_WEIGHTS'],device_id=0,rank=0,
                    t5_fsdp=False,dit_fsdp=False,use_sp=False,
                    t5_cpu=os.getenv('WAN_T5_CPU','1')=='1',convert_model_dtype=True)
                # The upstream VAE defaults to FP32 and can exceed 24 GB
                # during 720p decoding even with the denoiser offloaded.
                if torch.cuda.is_bf16_supported():
                    pipeline.vae.dtype=torch.bfloat16
            def instrument(*args,**kwargs):
                bar=tqdm(*args,**kwargs)
                count=bar.total or req['steps']
                for i,item in enumerate(bar):
                    yield item
                    send('progress',value=min(94,6+int(87*(i+1)/count)))
            ti.tqdm=instrument
            img=Image.open(req['image']).convert('RGB') if req.get('image') else None
            video=pipeline.generate(req['prompt'],img=img,size=SIZE_CONFIGS[size],max_area=MAX_AREA_CONFIGS[size],
                  frame_num=req['frames'],shift=cfg.sample_shift,sample_solver='unipc',sampling_steps=req['steps'],
                  guide_scale=cfg.sample_guide_scale,seed=req['seed'],offload_model=True)
            save_video(tensor=video[None],save_file=req['output'],fps=cfg.sample_fps,nrow=1,
                       normalize=True,value_range=(-1,1))
            del video
            send('done')
        except Exception as exc:
            traceback.print_exc()
            send('error',message='Wan ran out of GPU memory.' if 'out of memory' in str(exc).lower()
                 else 'Wan generation failed. Check the worker log.')
            return

if __name__=='__main__':
    main()

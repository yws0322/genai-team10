import json
import os
import sys

import torch
from transformers import AutoModelForImageTextToText, AutoProcessor

if os.environ.get('PM_GPU_ASSIGNED')!='1' or not os.environ.get('CUDA_VISIBLE_DEVICES') or not torch.cuda.is_available():
    raise RuntimeError('Assign a reserved CUDA device before enabling Qwen.')
job=json.load(sys.stdin)
path=os.environ['QWEN_PATH']
model=AutoModelForImageTextToText.from_pretrained(path,torch_dtype=torch.bfloat16,
                                                 device_map='auto',local_files_only=True)
processor=AutoProcessor.from_pretrained(path,local_files_only=True)
prompt=job['policy']+'\nReturn only JSON matching this schema.\n'+json.dumps(job['schema'])+'\n'+json.dumps(job['context'])
messages=[{'role':'user','content':[{'type':'image','image':name} for name in job['images']]
                                   +[{'type':'text','text':prompt}]}]
encoded=processor.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,
                                        return_dict=True,return_tensors='pt').to(model.device)
result=model.generate(**encoded,max_new_tokens=3400,do_sample=False)
text=processor.decode(result[0][encoded.input_ids.shape[1]:],skip_special_tokens=True)
left,right=text.find('{'),text.rfind('}')
print(text[left:right+1])

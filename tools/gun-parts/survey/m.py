import sys,pickle,re,collections,numpy as np
D='/mnt/project-files/gun-positions/measure/'
sys.path.insert(0,D); import assemble
S='/mnt/user-data/uploads/Stream Work/Gun Positions/'
models=assemble.Models(S+'results/models.zip',S+'results extra/models.zip',S+'results 2/models.zip',S.replace('Gun Positions','Shared Attachments')+'results/models.zip',S.replace('Gun Positions','Shared Attachments')+'results7/models.zip',S.replace('Gun Positions','Gun Sounds')+'barrel-results/models.zip')
W,M,K,_=pickle.load(open(D+'all.pkl','rb')); G=pickle.load(open(D+'G.pkl','rb')); 
nm=lambda n:('meshes/'+n).replace('meshes/meshes/','meshes/')
def default(k):
    out={}
    for m in G[k][1]:
        x=M[m]
        if not x['inc'] and (x['ap'] not in out or x['model'] and not M[out[x['ap']]]['model']): out[x['ap']]=m
    return list(out.values())
def gun(k,parts): return assemble.build(models,nm(W[k]['first'] or W[k]['world']),[(m,nm(M[m]['model'])) for m in parts if M[m]['model']])

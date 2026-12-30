# ELO FFTCG v1. Hypothèses marquées [H].
import json,glob,csv,sys,collections,datetime as dt
CACHE=sys.argv[1]; OUT=sys.argv[2]
INIT=1500; K_NEW=40; K_STD=20; N_NEW=30      # [H1 validé] barème FIDE : K=40 sur 30 premiers matchs, puis 20
MIN_MATCHS=5; INACTIF_JOURS=365
TOUJOURS_AFFICHES=set(); MASQUES=set(); HORS_CLASSEMENT={'Flash'}  # décision Cédric 2026-12-09 : Flash visible dans « Tous », jamais classé             # [H6] affichage : >=10 matchs ; inactif si rien depuis 12 mois
ALIAS={ # [H5] fusion des fautes de frappe évidentes, à valider
 'Ced':'Cedric','Cedri':'Cedric','Cedrix':'Cedric','Cefric':'Cedric','Czdric':'Cedric','Cédric':'Cedric',
 'Jérôme':'Jerome','José':'Jose','José 3-0':'Jose','Matteis':'Matheis','Mattheid':'Matheis','Mattheirs':'Matheis','Mattheis':'Matheis',
 # Tournois ABJ (autre orga, externes.txt) : pseudos donnés par Cédric le 21/12/2026
 'Didier':'Hugues','Holden':'Hugues','Lastdreamer':'Lucien','Cryoslinger':'Theo','masagame':'Kevin','Malipit':'Nico',
 'Kellox':'Jose','NoireNeige':'Cassandre','Noirneige':'Cassandre','Palourde':'Perle','Epsyrale':'Luka','Celice':'Cécile','Mat':'Matheis','Misoukz':'Jerome','Cryo':'Theo','Layvu':'Souhil',
 'Kelloxx':'Jose','Keloxx':'Jose','Espyrale':'Luka','Théo':'Theo','Kévin':'Kevin','Mathéis':'Matheis','Chang Wei':'Chang-Wei','Nicolas':'Nico',  # variantes vues dans ces tournois (Nicolas=Nico confirmé)
 'Higues':'Hugues','Chris':'Criss','Thei':'Theo','Flashbulb':'Flash','Loic':'Flash','Kaishun':'Cedric','Ivan':'Yvann','Kim':'Kimberley','Luca':'Luka','Nico Beauvois':'Nico','Icham':'Hicham','Kevib':'Kevin','Cryss':'Criss','Pierre-Cle':'Pierre-Clement',
}
EXCLUS_NOMS={'A','H','V','Hk','Nouveau'}      # [H6] tournoi test 26/10/2023 (A,H,V,Hk) + 'Nouveau' anonyme
EXCLUS_TOURNOIS={18864910,18865095,18865172}  # 17/12/2026 : essais ratés sur Challonge, remplacés par manuel/2026-12-17.csv (Cédric)
T=[json.load(open(f))['tournament'] for f in glob.glob(CACHE+'/t/*.json')]
T=[t for t in T if t['id'] not in EXCLUS_TOURNOIS]
# Tournois saisis à la main : manuel/AAAA-MM-JJ.csv, lignes « ronde;joueur1;joueur2;vainqueur[;score] »
# (score facultatif « 14-6 », dégâts joueur1-joueur2) ; bye : « ronde;joueur;BYE; » (compté à part, hors ELO)
import os
for f in sorted(glob.glob(os.path.join(os.path.dirname(CACHE.rstrip('/')),'manuel','*.csv'))):
  date=os.path.basename(f)[:10]; ids={}; ms=[]
  for line in open(f,encoding='utf-8'):
    c=[x.strip() for x in line.split(';')]
    if len(c)<4 or not c[0].isdigit(): continue
    if c[2].upper()=='BYE': ids.setdefault(c[1],len(ids)+1); continue
    for n in c[1:3]: ids.setdefault(n,len(ids)+1)
    ms.append({'match':{'round':int(c[0]),'player1_id':ids[c[1]],'player2_id':ids[c[2]],'winner_id':ids.get(c[3]),'scores_csv':c[4] if len(c)>4 else '','state':'complete'}})
  T.append({'id':'manuel-'+date,'url':'manuel-'+date,'started_at':date+'T20:00:00','created_at':date,'state':'complete','tournament_type':'swiss',
    'participants':[{'participant':{'id':i,'name':n,'final_rank':None}} for n,i in ids.items()],'matches':ms})
T=[t for t in T if not any('&' in p['participant']['name'] for p in t['participants'])]  # [H8] 2v2 exclu
T.sort(key=lambda t:t['started_at'] or t['created_at'])
R=collections.defaultdict(lambda:INIT); N=collections.Counter(); W=collections.Counter(); L=collections.Counter(); D=collections.Counter()
last={}; first={}; peak={}; hist=[]; ntourn=collections.defaultdict(set); evo=[]; tourn=[]
def moy(p,c,n):
  # moyenne par match, sur les seuls matchs dont le score a été saisi
  return [round(p/n,1),round(c/n,1),round((p-c)/n,1)] if n else ['','','']
def degats(sc):
  # « 14-5 » : dégâts infligés par joueur1 - par joueur2 (informatif, hors ELO)
  try:
    a,b=sc.split(',')[0].split('-'); return int(a),int(b)
  except Exception: return None
GP=collections.Counter(); GC=collections.Counter(); GN=collections.Counter(); BYE=collections.Counter(); GIANT=collections.Counter(); SEQ=collections.defaultdict(list)
ALIAS_MIN={k.lower():v for k,v in ALIAS.items()}
def canon(n): n=n.strip(); return ALIAS.get(n,ALIAS_MIN.get(n.lower(),n))
for t in T:
  date=(t['started_at'] or t['created_at'])[:10]
  pid={}
  for p in t['participants']:
    p=p['participant']; pid[p['id']]=canon(p['name'])
    for g in p.get('group_player_ids') or []: pid[g]=canon(p['name'])
  nh0=len(hist); start=dict(R)
  # Byes (informatif, hors ELO) : joueur absent d'une ronde suisse alors qu'il joue plus tard, ou seul absent de la ronde
  if t.get('tournament_type')=='swiss':
    rounds=collections.defaultdict(set)
    for m in t['matches']:
      m=m['match']
      if m['player1_id'] and m['player2_id']: rounds[m['round']]|={m['player1_id'],m['player2_id']}
    act=[p['participant']['id'] for p in t['participants'] if p['participant'].get('active',True)]
    for rn,s_ in rounds.items():
      miss=[i for i in act if i not in s_]
      for i in miss:
        later=any(i in s2 for r2,s2 in rounds.items() if r2>rn)
        if later or len(miss)==1:
          nm=canon(next(p['participant']['name'] for p in t['participants'] if p['participant']['id']==i))
          if nm not in EXCLUS_NOMS: BYE[nm]+=1
  ms=[m['match'] for m in t['matches'] if m['match']['state']=='complete']  # [H4] matchs ouverts/non joués ignorés
  for rnd in sorted({m['round'] for m in ms}):           # [H2] ronde par ronde : ratings figés en début de ronde
    delta=collections.Counter()
    for m in [m for m in ms if m['round']==rnd]:
      a,b=pid.get(m['player1_id']),pid.get(m['player2_id'])
      if not a or not b or a in EXCLUS_NOMS or b in EXCLUS_NOMS or a==b: continue
      sa=1.0 if m['winner_id']==m['player1_id'] else 0.0 if m['winner_id']==m['player2_id'] else 0.5  # [H3] résultat du match, pas des parties
      ea=1/(1+10**((R[b]-R[a])/400))
      ka=K_NEW if N[a]<N_NEW else K_STD; kb=K_NEW if N[b]<N_NEW else K_STD
      delta[a]+=ka*(sa-ea); delta[b]+=kb*((1-sa)-(1-ea))
      for x,s in((a,sa),(b,1-sa)):
        N[x]+=1; (W if s==1 else L if s==0 else D)[x]+=1; last[x]=date; first.setdefault(x,date); ntourn[x].add(t['id'])
      hist.append((date,t['url'],rnd,a,b,m['scores_csv'],{1:a,0:b}.get(sa,'nul')))
      # séries et « tueur de géants » (écart d'ELO avant le match, en faveur du perdant, >= 200)
      if sa!=0.5:
        wn,ln=(a,b) if sa==1 else (b,a)
        if R[ln]-R[wn]>=200: GIANT[wn]+=1
        SEQ[wn].append((1,date)); SEQ[ln].append((0,date))
      g=degats(m['scores_csv'] or '')
      if g: GP[a]+=g[0]; GC[a]+=g[1]; GP[b]+=g[1]; GC[b]+=g[0]; GN[a]+=1; GN[b]+=1
    for x,d in delta.items(): R[x]+=d; peak[x]=max(peak.get(x,0),R[x])
  # bilan du tournoi
  played=collections.Counter(); wins=collections.Counter(); before={}
  for h in hist[nh0:]:
    for x in h[3:5]: played[x]+=1
    if h[6]!='nul': wins[h[6]]+=1
  if played:
    fr={canon(p['participant']['name']):p['participant'].get('final_rank') for p in t['participants']}
    if t['state']=='complete' and any(fr.get(x)==1 for x in played): win=[x for x in played if fr.get(x)==1]
    else: mw=max(wins.values() or [0]); win=sorted(x for x in played if wins[x]==mw)
    tourn.append((date,t['url'],len(played),len(hist)-nh0,' / '.join(win),'clôturé' if t['state']=='complete' else 'non clôturé'))
    for x in played: evo.append((date,t['url'],x,round(R[x]),round(R[x]-start.get(x,INIT)),wins[x],played[x]-wins[x]))
today=max(last.values())
rows=sorted(R,key=lambda x:-R[x])
SAISON1=collections.Counter()
# Classements annuels : chaque saison repart de 1500, mêmes règles ; classé = >=5 matchs dans l'année
def saison(Ts):
  R2=collections.defaultdict(lambda:INIT); N2=collections.Counter(); W2=collections.Counter(); L2=collections.Counter(); D2=collections.Counter()
  pk={}; fi={}; la={}; nt=collections.defaultdict(set); gp=collections.Counter(); gc=collections.Counter(); gn=collections.Counter()
  for t in Ts:
    date=(t['started_at'] or t['created_at'])[:10]
    pid={}
    for p in t['participants']:
      p=p['participant']; pid[p['id']]=canon(p['name'])
      for g in p.get('group_player_ids') or []: pid[g]=canon(p['name'])
    ms=[m['match'] for m in t['matches'] if m['match']['state']=='complete']
    for rnd in sorted({m['round'] for m in ms}):
      delta=collections.Counter()
      for m in [m for m in ms if m['round']==rnd]:
        a,b=pid.get(m['player1_id']),pid.get(m['player2_id'])
        if not a or not b or a in EXCLUS_NOMS or b in EXCLUS_NOMS or a==b: continue
        sa=1.0 if m['winner_id']==m['player1_id'] else 0.0 if m['winner_id']==m['player2_id'] else 0.5
        ea=1/(1+10**((R2[b]-R2[a])/400))
        ka=K_NEW if N2[a]<N_NEW else K_STD; kb=K_NEW if N2[b]<N_NEW else K_STD
        delta[a]+=ka*(sa-ea); delta[b]+=kb*((1-sa)-(1-ea))
        for x,sc in((a,sa),(b,1-sa)):
          N2[x]+=1; (W2 if sc==1 else L2 if sc==0 else D2)[x]+=1; la[x]=date; fi.setdefault(x,date); nt[x].add(t['id'])
        g=degats(m['scores_csv'] or '')
        if g: gp[a]+=g[0]; gc[a]+=g[1]; gp[b]+=g[1]; gc[b]+=g[0]; gn[a]+=1; gn[b]+=1
      for x,d in delta.items(): R2[x]+=d; pk[x]=max(pk.get(x,0),R2[x])
  out=[]; r=0
  for x in sorted(R2,key=lambda x:-R2[x]):
    st='Légende éternelle' if x in HORS_CLASSEMENT else 'actif' if N2[x]>=MIN_MATCHS else 'provisoire'
    if st=='actif': r+=1
    out.append([r if st=='actif' else '',x,round(R2[x]),round(pk[x]),N2[x],W2[x],L2[x],D2[x],len(nt[x]),fi[x],la[x],st,gp[x],gc[x],gp[x]-gc[x]]+moy(gp[x],gc[x],gn[x]))
  return out
with open(OUT+'/annuel.csv','w',newline='',encoding='utf-8') as f:
  w=csv.writer(f,delimiter=';'); w.writerow(['annee','rang','joueur','elo','pic','matchs','V','D','N','tournois','premier','dernier','statut','degats_pour','degats_contre','diff_degats','moy_pour','moy_contre','moy_diff'])
  for an in sorted({(t['started_at'] or t['created_at'])[:4] for t in T}):
    for row in saison([t for t in T if (t['started_at'] or t['created_at'])[:4]==an]):
      w.writerow([an]+row)
      if row[0]==1 and int(an)<dt.date.today().year: SAISON1[row[1]]+=1  # saison terminée uniquement

def series(seq):
  best=cur=0; bestd=''
  for v,d in seq:
    cur=cur+1 if v else 0
    if cur>best: best,bestd=cur,d
  run=0
  if seq:
    last=seq[-1][0]
    for v,_ in reversed(seq):
      if v!=last: break
      run+=1
    run=run if last else -run
  return best,bestd,run
WINS=collections.Counter()
for tr in tourn:
  if ' / ' not in tr[4] and tr[4]: WINS[tr[4]]+=1
def badges(x):
  b=[]
  if N[x]>=400: b.append('Légende du club')
  elif N[x]>=250: b.append('Vétéran')
  elif N[x]>=100: b.append('Centurion')
  nt=len(ntourn[x])
  if nt>=100: b.append('Pilier')
  elif nt>=50: b.append('Assidu')
  if WINS[x]>=25: b.append('Collectionneur')
  elif WINS[x]>=10: b.append('Multi-champion')
  elif WINS[x]>=1: b.append('Champion')
  if SAISON1[x]: b.append('Roi de la saison' + (' ×%d'%SAISON1[x] if SAISON1[x]>1 else ''))
  if GIANT[x]: b.append('Tueur de géants' + (' ×%d'%GIANT[x] if GIANT[x]>1 else ''))
  if series(SEQ[x])[0]>=10: b.append('Inarrêtable')
  if peak.get(x,0)>=1800: b.append('Sommet 1800')
  if GN[x]>=30 and GP[x]/GN[x]>=12: b.append('Agro')
  if GN[x]>=30 and GC[x]/GN[x]<=9: b.append('Mur')
  return b
with open(OUT+'/classement_elo.csv','w',newline='',encoding='utf-8') as f:
  w=csv.writer(f,delimiter=';'); w.writerow(['rang','joueur','elo','pic','matchs','V','D','N','tournois','premier','dernier','statut','degats_pour','degats_contre','diff_degats','moy_pour','moy_contre','moy_diff','byes','serie_max','serie_max_date','serie_en_cours','tournois_gagnes','badges'])
  r=0
  for x in rows:
    inactif=(dt.date.fromisoformat(today)-dt.date.fromisoformat(last[x])).days>INACTIF_JOURS
    st='masqué' if x in MASQUES else 'Légende éternelle' if x in HORS_CLASSEMENT else 'actif' if x in TOUJOURS_AFFICHES else 'provisoire' if N[x]<MIN_MATCHS else 'inactif' if inactif else 'actif'
    if st=='actif': r+=1
    w.writerow([r if st=='actif' else '',x,round(R[x]),round(peak[x]),N[x],W[x],L[x],D[x],len(ntourn[x]),first[x],last[x],st,GP[x],GC[x],GP[x]-GC[x]]+moy(GP[x],GC[x],GN[x])+[BYE[x]]+list(series(SEQ[x]))+[WINS[x],'|'.join(badges(x))])
with open(OUT+'/historique_matchs.csv','w',newline='',encoding='utf-8') as f:
  w=csv.writer(f,delimiter=';'); w.writerow(['date','tournoi','ronde','joueur1','joueur2','score','vainqueur']); w.writerows(hist)
with open(OUT+'/evolution.csv','w',newline='',encoding='utf-8') as f:
  w=csv.writer(f,delimiter=';'); w.writerow(['date','tournoi','joueur','elo','variation','victoires','defaites']); w.writerows(evo)
with open(OUT+'/tournois.csv','w',newline='',encoding='utf-8') as f:
  w=csv.writer(f,delimiter=';'); w.writerow(['date','tournoi','joueurs','matchs','vainqueur','etat']); w.writerows(tourn)

# Confrontations directes (victoires/défaites par adversaire)
VS=collections.defaultdict(lambda:[0,0])
for h in hist:
  a,b,w=h[3],h[4],h[6]
  if w==a: VS[(a,b)][0]+=1; VS[(b,a)][1]+=1
  elif w==b: VS[(b,a)][0]+=1; VS[(a,b)][1]+=1
with open(OUT+'/confrontations.csv','w',newline='',encoding='utf-8') as f:
  w=csv.writer(f,delimiter=';'); w.writerow(['joueur','adversaire','V','D'])
  for (a,b),(v,d) in sorted(VS.items()): w.writerow([a,b,v,d])
print(len(T),'tournois,',len(hist),'matchs, référence',today)

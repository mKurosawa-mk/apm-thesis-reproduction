// Based on the C search supplied in the rereview handoff. Invoke via run_distance_search.py.
// Independent exhaustive search: no nontrivial M-type logical of weight <= W.
// M-type logical: v in ker(Hbar), v not in rowspace(Hown).
// Enumerates all zero-syndrome sets reachable by unsatisfied-check branching
// with root = minimum column (complete for all circuits; any nontrivial
// kernel word contains a nontrivial circuit of no larger weight).
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#define MAXN 4096
#define MAXM 1024
#define WB (MAXN/64)
int n,m,P;
int rowcols[2][MAXM][16], rowdeg[2][MAXM];
int colrows[2][MAXN][3];
int bar, own, W;
uint64_t basis[MAXM][WB]; int pivot[MAXM]; int nb=0; int pivrow[MAXN];
int sel[64], nsel; char insel[MAXN]; int forb[MAXN]; uint64_t mark[MAXN]; uint64_t stamp=0;
int odd[MAXM]; int oddcnt=0; int grp[3];
long long nodes=0, kernels=0, nontriv=0; int minfound=1<<30;
int words;
void read_mat(FILE*f,int s){ int mm,nn,pp; fscanf(f,"%d %d %d",&mm,&nn,&pp); m=mm;n=nn;P=pp;
  int cc[MAXN]; memset(cc,0,sizeof cc);
  for(int r=0;r<m;r++){ rowdeg[s][r]=12; for(int k=0;k<12;k++){int c; fscanf(f,"%d",&c); rowcols[s][r][k]=c; colrows[s][c][cc[c]++]=r;} } }
void build_basis(){ words=(n+63)/64; memset(pivrow,-1,sizeof pivrow);
  for(int r=0;r<m;r++){ uint64_t v[WB]; memset(v,0,sizeof v);
    for(int k=0;k<12;k++){int c=rowcols[own][r][k]; v[c>>6]^=1ULL<<(c&63);}
    for(;;){ int hb=-1; for(int w=words-1;w>=0;w--) if(v[w]){hb=w*64+63-__builtin_clzll(v[w]);break;}
      if(hb<0) break; if(pivrow[hb]<0){ memcpy(basis[nb],v,sizeof v); pivrow[hb]=nb++; break;}
      uint64_t*b=basis[pivrow[hb]]; for(int w=0;w<words;w++) v[w]^=b[w]; } } }
int in_rowspace(){ uint64_t v[WB]; memset(v,0,sizeof v);
  for(int i=0;i<nsel;i++){int c=sel[i]; v[c>>6]^=1ULL<<(c&63);}
  for(;;){ int hb=-1; for(int w=words-1;w>=0;w--) if(v[w]){hb=w*64+63-__builtin_clzll(v[w]);break;}
    if(hb<0) return 1; if(pivrow[hb]<0) return 0; uint64_t*b=basis[pivrow[hb]]; for(int w=0;w<words;w++) v[w]^=b[w]; } }
char isodd[MAXM]; int oddlist[MAXM]; int oddpos[MAXM];
static inline void flip(int r){ int g=r/P; if(isodd[r]){ isodd[r]=0; int p=oddpos[r]; int last=oddlist[--oddcnt]; oddlist[p]=last; oddpos[last]=p; grp[g]--; }
  else { isodd[r]=1; oddpos[r]=oddcnt; oddlist[oddcnt++]=r; grp[g]++; } }
int root;
void dfs(int budget){ nodes++;
  if(oddcnt==0){ kernels++; if(!in_rowspace()){ nontriv++; if(nsel<minfound){minfound=nsel; fprintf(stderr,"NONTRIVIAL weight %d root %d:",nsel,root); for(int i=0;i<nsel;i++) fprintf(stderr," %d",sel[i]); fprintf(stderr,"\n");} } return; }
  if(budget==0) return;
  if(budget==1){ if(oddcnt!=3||grp[0]!=1||grp[1]!=1||grp[2]!=1) return; int r=oddlist[0];
    for(int j=0;j<12;j++){int c=rowcols[bar][r][j]; if(c<=root||insel[c]||forb[c]) continue; int ok=1; for(int k=0;k<3;k++) if(!isodd[colrows[bar][c][k]]) ok=0;
      if(ok){ nodes++; sel[nsel++]=c; kernels++; if(!in_rowspace()){ nontriv++; if(nsel<minfound){minfound=nsel; fprintf(stderr,"NONTRIVIAL weight %d root %d:",nsel,root); for(int i=0;i<nsel;i++) fprintf(stderr," %d",sel[i]); fprintf(stderr,"\n");}} nsel--; } }
    return; }
  int mx=grp[0]; if(grp[1]>mx)mx=grp[1]; if(grp[2]>mx)mx=grp[2]; if(mx>budget) return;
  if(budget>=2){ stamp++; int t=0; for(int i=0;i<oddcnt;i++){int r=oddlist[i]; int hit=0; for(int j=0;j<12;j++){int c=rowcols[bar][r][j]; if(c>root&&!insel[c]&&!forb[c]&&mark[c]==stamp){hit=1;break;}} if(!hit){t++; if(t>budget) return; for(int j=0;j<12;j++){int c=rowcols[bar][r][j]; mark[c]=stamp;}}} }
  int best=-1,bc=99, cand[16],bcand[16];
  for(int i=0;i<oddcnt;i++){ int r=oddlist[i], k=0;
    for(int j=0;j<12;j++){int c=rowcols[bar][r][j]; if(c>root && !insel[c] && !forb[c]) cand[k++]=c;}
    if(k==0) return; if(k<bc){bc=k;best=r;memcpy(bcand,cand,k*sizeof(int)); if(k==1)break;} }
  for(int i=0;i<bc;i++){ int c=bcand[i]; sel[nsel++]=c; insel[c]=1; for(int j=0;j<3;j++) flip(colrows[bar][c][j]);
    dfs(budget-1); for(int j=0;j<3;j++) flip(colrows[bar][c][j]); insel[c]=0; nsel--; forb[c]++; }
  for(int i=0;i<bc;i++) forb[bcand[i]]--; }
int main(int argc,char**argv){ FILE*f=fopen(argv[1],"r"); char side=argv[2][0]; W=atoi(argv[3]); int T=argc>4?atoi(argv[4]):0; int R0=argc>5?atoi(argv[5]):0, R1=argc>6?atoi(argv[6]):1<<30; int ridx=-1;
  read_mat(f,0); read_mat(f,1); fclose(f);
  // side X: X-logical in ker HZ (bar=1), not in row HX (own=0)
  if(side=='X'){bar=1;own=0;} else {bar=0;own=1;}
  build_basis(); fprintf(stderr,"n=%d m=%d rank_own=%d W=%d side=%c\n",n,m,nb,W,side);
  for(root=0;root<n;root++){ if(T>0 && (root%P)>=T) continue; ridx++; if(ridx<R0||ridx>=R1) continue; nsel=1; sel[0]=root; insel[root]=1; for(int j=0;j<3;j++) flip(colrows[bar][root][j]);
    dfs(W-1); for(int j=0;j<3;j++) flip(colrows[bar][root][j]); insel[root]=0; }
  printf("roots[%d,%d) T=%d side=%c W=%d nodes=%lld kernel_sets=%lld nontrivial=%lld min_nontrivial=%d\n",R0,R1,T,side,W,nodes,kernels,nontriv,minfound==(1<<30)?-1:minfound);
  return 0; }

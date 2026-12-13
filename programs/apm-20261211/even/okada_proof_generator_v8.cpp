// Experimental hybrid exact base circuit enumerator, compatible with v6 graph format.
// Adds an EXACT last-two-variable closure to the Okada/Kasai unsatisfied-check DFS.
// No stored historical circuits, logical witnesses, or prior bad directions are read.
// Copyright (c) 2026 research prototype; no claim of full symbolic logical certification.
#include <algorithm>
#include <array>
#include <cstdlib>
#include <cmath>
#include <limits>
#include <bit>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <filesystem>
#include <sstream>
#include <stdexcept>
#include <cstdio>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif
#include <iostream>
#include <string>
#include <unordered_map>
#include <vector>
using namespace std;
using Bits = array<uint64_t,9>;
struct Hash { size_t operator()(Bits const& a)const noexcept {
 uint64_t h=0x9e3779b97f4a7c15ull;
 for(uint64_t x:a){x^=x>>33; x*=0xff51afd7ed558ccdull;x^=x>>33; h^=x+0x9e3779b97f4a7c15ull+(h<<6)+(h>>2);}return (size_t)h;
}};
static Bits bxor(Bits a,Bits const&b){for(int i=0;i<9;++i)a[i]^=b[i];return a;}
struct Search {
 int n,m,W,root,base_rows, mode; // mode 0=legacy; 1=closure; 2=packing; 3=combined
 vector<array<int,3>> cols;
 vector<vector<int>> adj;
 vector<Bits> cvec;
 unordered_map<Bits,vector<int>,Hash> by_col;
 vector<uint8_t> selected,forbidden;
 vector<int> S;
 Bits syndrome{};
 array<int,3> oddrows{};
 int oddtotal=0;
 int64_t nodes=0,pruned=0,terminal=0,nonminimal=0,shortcuts=0,packed_prunes=0;
 int maxdepth=0;
 int pack_max_rem=7;
 vector<uint64_t> blocked_rows;uint64_t stamp=0;
 int64_t node_limit;
 double sec_limit;
 chrono::steady_clock::time_point started;
 bool stop=false,save_hits=false;
 ostream* proof=nullptr;
 void emit_tag(char tag){if(proof)proof->put(tag);}
 vector<vector<int>> hits;
 Search(int n_,int m_,vector<array<int,3>> c,vector<vector<int>> a):n(n_),m(m_),base_rows(m_/3),cols(move(c)),adj(move(a)),cvec(n),selected(n),forbidden(n),blocked_rows(m){
  if(const char* x=getenv("PACK_MAX_REM"))pack_max_rem=atoi(x);
  for(int v=0;v<n;++v){for(int r:cols[v])cvec[v][r>>6]^=1ull<<(r&63);by_col[cvec[v]].push_back(v);}
 }
 void toggle(int v){for(int k:cols[v]){int old=(syndrome[k>>6]>>(k&63))&1u;syndrome[k>>6]^=1ull<<(k&63);oddrows[k/base_rows]+=old?-1:1;oddtotal+=old?-1:1;}}
 int pivot() const {for(int i=0;i<9;++i)if(syndrome[i])return 64*i+std::countr_zero(syndrome[i]);return -1;}
 bool circuit() const {
  Bits basis[576]{};int rank=0;
  for(int v:S){Bits x=cvec[v];while(true){int p=-1;for(int w=(m-1)/64;w>=0;--w)if(x[w]){p=64*w+63-std::countl_zero(x[w]);break;}if(p<0)break;if(!basis[p][p>>6]){basis[p]=x;rank++;break;}x=bxor(x,basis[p]);}}
  return rank==(int)S.size()-1;
 }
 void record(){if(circuit()){++terminal;if(save_hits){auto hit=S;sort(hit.begin(),hit.end());hits.push_back(move(hit));}}else ++nonminimal;}
 inline bool allowed(int v)const{return v>root && !selected[v] && !forbidden[v];}
 bool matching_impossible(int rem)const {
  if(rem>5)return false;
  if(oddrows[0]+oddrows[1]<=rem&&oddrows[0]+oddrows[2]<=rem&&oddrows[1]+oddrows[2]<=rem)return false;
  int rows[3][5], count[3]={};
  for(int wi=0;wi<(m+63)/64;++wi){uint64_t b=syndrome[wi];while(b){int r=64*wi+std::countr_zero(b);b&=b-1;int g=r/base_rows;rows[g][count[g]++]=r;}}
  for(int g=0;g<3;++g)for(int j=g+1;j<3;++j){
   int need=count[g]+count[j]-rem;if(need<=0)continue;
   unsigned edges[5]={};
   for(int a=0;a<count[g];++a)for(int v:adj[rows[g][a]])if(allowed(v)&&eligible(v,rem)){
    int r=cols[v][j];if(!(syndrome[r>>6]&(1ull<<(r&63))))continue;
    for(int b=0;b<count[j];++b)if(rows[j][b]==r){edges[a]|=1u<<b;break;}
   }
   unsigned reachable=1; bool enough=false;
   for(int a=0;a<count[g]&&!enough;++a){unsigned prev=reachable;while(prev){int mask=std::countr_zero(prev);prev&=prev-1;unsigned free=edges[a]&~unsigned(mask);while(free){unsigned bit=free&-free;free-=bit;unsigned next=mask|bit;if(std::popcount(next)>=need){enough=true;break;}reachable|=1u<<next;}if(enough)break;}}
   if(!enough)return true;
  }
  return false;
 }
 bool tight(int rem)const {return oddrows[0]==rem||oddrows[1]==rem||oddrows[2]==rem;}
 bool eligible(int v,int rem)const {
  for(int g=0;g<3;++g)if(oddrows[g]==rem){int r=cols[v][g];if(!(syndrome[r>>6]&(1ull<<(r&63))))return false;}
  return true;
 }
 void closure(){ // only called when oddtotal>0 and remaining==1 or2
  ++shortcuts;int rem=W-(int)S.size();
  // 1-variable completion, if it exists; checks the full syndrome, not merely the pivot.
  auto it=by_col.find(syndrome);
  if(it!=by_col.end())for(int v:it->second)if(allowed(v)){selected[v]=1;S.push_back(v);record();S.pop_back();selected[v]=0;}
  if(rem<2)return;
  int chk=pivot();
  // Every two-variable completion contains at least one variable incident on chk.
  for(int v:adj[chk])if(allowed(v)){
   Bits target=bxor(syndrome,cvec[v]);
   auto jt=by_col.find(target);if(jt==by_col.end())continue;
   for(int u:jt->second)if(u!=v && allowed(u)){
    // Avoid double-reporting pairs where BOTH variables touch the pivot check.
    bool u_pivot=false;for(int rr:cols[u])if(rr==chk){u_pivot=true;break;}
    if(u_pivot && u<v)continue;
    selected[v]=1;selected[u]=1;S.push_back(v);S.push_back(u);
    record();S.pop_back();S.pop_back();selected[v]=0;selected[u]=0;
   }
  }
 }
 // Each disjoint neighborhood set needs a separate additional variable.
 // The allowed candidate universe respects canonical sibling bans and the root.
 int packing_bound(int rem){
  if(rem>pack_max_rem || oddtotal<=rem)return 0;
  // FAST greedy independent set in the row-conflict graph induced by
  // currently available variables. If two chosen odd rows have disjoint
  // legal neighboring column sets, each needs a different added column.
  if(++stamp==0){fill(blocked_rows.begin(),blocked_rows.end(),0);++stamp;}int count=0;
  for(int wi=0;wi<(m+63)/64;++wi){
   uint64_t bits=syndrome[wi];
   while(bits){
    const int k=64*wi+std::countr_zero(bits);bits&=bits-1;
    if(blocked_rows[k]==stamp)continue;
    ++count;
    if(count>rem)return count;
    int legal=0;
    for(int v:adj[k])if(allowed(v)){
     ++legal;
     for(int t:cols[v])blocked_rows[t]=stamp;
    }
    if(!legal)return rem+1;
   }
  }
  return count;
 }
 void dfs(){
  if(stop)return;
  if(nodes==INT64_MAX){stop=true;return;}
  ++nodes;
  if(nodes>node_limit || ((nodes&65535)==0 && chrono::duration<double>(chrono::steady_clock::now()-started).count()>sec_limit)){stop=true;return;}
  maxdepth=max(maxdepth,(int)S.size());
  if(oddtotal==0){emit_tag('Z');record();return;}
  int rem=W-(int)S.size();
  int bound=max({oddrows[0],oddrows[1],oddrows[2],(oddtotal+2)/3});
  if(bound>rem){emit_tag('B');++pruned;return;}
  if((mode==1 || mode>=3) && rem<=2){emit_tag('C');closure();return;}
  if(mode>=2 && packing_bound(rem)>rem){emit_tag('P');++pruned;++packed_prunes;return;}
  if(mode==5&&matching_impossible(rem)){emit_tag('M');++pruned;return;}
  bool use_tight=mode>=4&&tight(rem);
  int chk=pivot();bool any_child=false;for(int v:adj[chk])if(allowed(v)&&(!use_tight||eligible(v,rem))){any_child=true;break;}
  emit_tag(use_tight?'T':any_child?'I':'N');
  vector<int> bans;
  for(int v:adj[chk]){
   if(use_tight&&!eligible(v,rem))continue;
   if(allowed(v)){
    selected[v]=1;S.push_back(v);toggle(v);
    dfs();toggle(v);S.pop_back();selected[v]=0;
    if(stop)break;
   }
   if(!forbidden[v]){forbidden[v]=1;bans.push_back(v);}
  }
  for(int v:bans)forbidden[v]=0;
 }
 void run(int rt,int wt,int md,int64_t limit,double secs,bool hits_){
  root=rt;W=wt;mode=md;node_limit=limit;sec_limit=secs;save_hits=hits_;
  nodes=pruned=terminal=nonminimal=shortcuts=packed_prunes=0;maxdepth=0;stop=false;hits.clear();
  fill(selected.begin(),selected.end(),0);fill(forbidden.begin(),forbidden.end(),0);syndrome={};oddrows={};oddtotal=0;
  selected[root]=1;S={root};toggle(root);started=chrono::steady_clock::now();dfs();
 }
};

// Checkpointed, iterative form of the exact same DFS used above.
// The checkpoint is a proof-prefix cursor, NOT a partial certificate.
// The independent checker accepts only a COMPLETE proof tree.
struct ResumeSearch: Search {
 struct Frame {
  int vertex=-1; // root or the column taken from the parent
  int phase=0;   // 0=unentered, 1=branching, 2=returning from child
  int row=-1, next=0, pending=-1;
  vector<int> bans;
 };
 vector<Frame> stack;
 filesystem::path state_path,proof_path;
 string graph_sha,engine_sha;
 uint64_t prefix_hash=1469598103934665603ull,proof_bytes=0;
 int64_t start_nodes=0, checkpoint_every=1000000;
 int root_index=0;
 bool finished=false,was_resumed=false;
 ofstream proof_stream;
 ResumeSearch(int nn,int mm,vector<array<int,3>> cc,vector<vector<int>> aa):
  Search(nn,mm,move(cc),move(aa)){}
 void tag(char c){
  Search::emit_tag(c);
  prefix_hash=(prefix_hash ^ (uint8_t)c)*1099511628211ull;
  ++proof_bytes;
 }
 static void replace_atomic(filesystem::path const& a,filesystem::path const& b){
#ifdef _WIN32
  if(!MoveFileExW(a.c_str(),b.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))
   throw runtime_error("checkpoint atomic replacement failed");
#else
  filesystem::rename(a,b);
#endif
 }
 void save_state(){
  proof_stream.flush();
  if(!proof_stream)throw runtime_error("proof prefix flush failed");
  // Invariant: the checkpoint never points beyond the persisted proof prefix.
  filesystem::path tmp=state_path;tmp += ".new";
  {
   ofstream o(tmp,ios::binary|ios::trunc);
   if(!o)throw runtime_error("cannot write checkpoint");
   o<<"OKADA_DFS_RESUME_V1\n"<<graph_sha<<"\n"<<engine_sha<<"\n";
   o<<n<<' '<<m<<' '<<root_index<<' '<<root<<' '<<W<<' '<<mode<<' '<<int(finished)<<'\n';
   o<<nodes<<' '<<pruned<<' '<<terminal<<' '<<nonminimal<<' '
    <<shortcuts<<' '<<packed_prunes<<' '<<maxdepth<<'\n';
   o<<proof_bytes<<' '<<prefix_hash<<'\n';
   o<<stack.size()<<'\n';
   for(auto const& f:stack){
    o<<f.vertex<<' '<<f.phase<<' '<<f.row<<' '<<f.next<<' '<<f.pending<<' '<<f.bans.size();
    for(int v:f.bans)o<<' '<<v;
    o<<'\n';
   }
   o.flush();if(!o)throw runtime_error("checkpoint write failed");
  }
  replace_atomic(tmp,state_path);
 }
 void verify_prefix_and_trim(){
  if(!filesystem::is_regular_file(proof_path))throw runtime_error("checkpoint proof prefix missing");
  auto length=filesystem::file_size(proof_path);
  if(length<proof_bytes)throw runtime_error("checkpoint is newer than proof prefix (truncated proof)");
  // A crash may have appended uncommitted tags after the last atomic snapshot.
  if(length>proof_bytes)filesystem::resize_file(proof_path,proof_bytes);
  ifstream in(proof_path,ios::binary);
  if(!in)throw runtime_error("cannot inspect proof prefix");
  uint64_t digest=1469598103934665603ull,ct=0;
  array<char,65536> buf{};
  while(in){
   in.read(buf.data(),buf.size());auto got=in.gcount();
   for(streamsize i=0;i<got;++i)digest=(digest^(uint8_t)buf[i])*1099511628211ull;
   ct+=(uint64_t)got;
  }
  if(ct!=proof_bytes||digest!=prefix_hash)throw runtime_error("checkpoint proof prefix tampered or corrupted");
 }
 void load_state(){
  ifstream in(state_path,ios::binary);
  string magic,stored_graph,stored_engine;
  if(!getline(in,magic)||magic!="OKADA_DFS_RESUME_V1"||!getline(in,stored_graph)||!getline(in,stored_engine))
   throw runtime_error("invalid checkpoint header");
  if(stored_graph!=graph_sha||stored_engine!=engine_sha)
   throw runtime_error("checkpoint graph/engine mismatch; preserve existing files and use a NEW output folder");
  int nn,mm,idx,rt,ww,md,done;
  if(!(in>>nn>>mm>>idx>>rt>>ww>>md>>done) ||
      nn!=n||mm!=m||idx!=root_index||rt!=root||ww!=W||md!=mode||(done!=0&&done!=1))
   throw runtime_error("checkpoint root/parameters mismatch");
  finished=done!=0;
  if(!(in>>nodes>>pruned>>terminal>>nonminimal>>shortcuts>>packed_prunes>>maxdepth)||
     nodes<0||pruned<0||terminal<0||nonminimal<0||shortcuts<0||packed_prunes<0||maxdepth<0)
   throw runtime_error("invalid checkpoint counters");
  if(!(in>>proof_bytes>>prefix_hash))throw runtime_error("checkpoint prefix digest missing");
  size_t nf;
  if(!(in>>nf)||nf>size_t(W+2)||(nf==0&&!finished)||(nf>0&&finished))
   throw runtime_error("invalid checkpoint stack depth");
  for(size_t k=0;k<nf;++k){
   Frame f;size_t nb;
   if(!(in>>f.vertex>>f.phase>>f.row>>f.next>>f.pending>>nb)||nb>size_t(n))
    throw runtime_error("invalid checkpoint frame");
   if(f.vertex<0||f.vertex>=n||f.phase<0||f.phase>2||f.next<0||
      (f.row!=-1&&(f.row<0||f.row>=m))||
      (f.pending!=-1&&(f.pending<0||f.pending>=n)))
    throw runtime_error("out-of-range checkpoint cursor");
   if(k==0&&f.vertex!=root)throw runtime_error("incorrect root cursor");
   if(k>0&&f.vertex<=root)throw runtime_error("incorrect child cursor");
   for(size_t i=0;i<nb;++i){int v;if(!(in>>v)||v<0||v>=n)throw runtime_error("invalid banned vertex");f.bans.push_back(v);}
   stack.push_back(move(f));
  }
  string extra;if(in>>extra)throw runtime_error("trailing checkpoint fields");
  fill(selected.begin(),selected.end(),0);
  fill(forbidden.begin(),forbidden.end(),0);
  syndrome={};oddrows={};oddtotal=0;S.clear();
  for(auto const& f:stack){
   if(selected[f.vertex])throw runtime_error("duplicate selected vertex in checkpoint");
   selected[f.vertex]=1;S.push_back(f.vertex);toggle(f.vertex);
  }
  for(auto const& f:stack){
   for(int v:f.bans){if(forbidden[v])throw runtime_error("duplicate forbidden vertex in checkpoint");forbidden[v]=1;}
  }
  verify_prefix_and_trim();
  was_resumed=true;
 }
 void initialize(int idx,int rt,int wt,int md,filesystem::path cp,filesystem::path pr,
                 string const& graph_digest,string const& engine_digest,int64_t per_save){
  root_index=idx;root=rt;W=wt;mode=md;
  state_path=move(cp);proof_path=move(pr);
  graph_sha=graph_digest;engine_sha=engine_digest;
  checkpoint_every=max<int64_t>(1,per_save);
  if(graph_sha.size()!=64||engine_sha.size()!=64)
   throw runtime_error("checkpoint requires full graph/engine SHA256 inputs");
  if(filesystem::exists(state_path))load_state();
  else{
   if(filesystem::exists(proof_path))
    throw runtime_error("orphaned partial proof: no matching checkpoint; preserve data and investigate");
   fill(selected.begin(),selected.end(),0);
   fill(forbidden.begin(),forbidden.end(),0);
   selected[root]=1;S={root};toggle(root);
   stack.push_back(Frame{root,0,-1,0,-1,{}});
   ofstream fresh(proof_path,ios::binary|ios::trunc);
   if(!fresh)throw runtime_error("cannot create proof prefix");
   fresh.close();
  }
  proof_stream.open(proof_path,ios::binary|ios::app);
  if(!proof_stream)throw runtime_error("cannot append to proof prefix");
  proof=&proof_stream;
  save_hits=false; // The independent proof checker reconstructs all circuits at completion.
  start_nodes=nodes;
  if(!was_resumed)save_state();
 }
 void pop_node(){
  Frame f=move(stack.back());
  for(int v:f.bans){if(!forbidden[v])throw runtime_error("forbidden restore mismatch");forbidden[v]=0;}
  if(S.empty()||S.back()!=f.vertex)throw runtime_error("selected path mismatch");
  toggle(f.vertex);S.pop_back();selected[f.vertex]=0;
  stack.pop_back();
 }
 bool advance(int64_t per_run_nodes,double seconds){
  started=chrono::steady_clock::now();
  int64_t last_save=nodes;
  while(!stack.empty()){
   Frame& f=stack.back();
   if(f.phase==0){
    if(nodes-start_nodes>=per_run_nodes ||
       (nodes>start_nodes && ((nodes-start_nodes)&65535)==0 &&
        chrono::duration<double>(chrono::steady_clock::now()-started).count()>seconds)){
     save_state();return false;
    }
    if(nodes==INT64_MAX)throw runtime_error("node counter overflow");
    ++nodes;
    maxdepth=max(maxdepth,(int)S.size());
    if(oddtotal==0){tag('Z');record();pop_node();}
    else{
     int rem=W-(int)S.size();
     int bound=max({oddrows[0],oddrows[1],oddrows[2],(oddtotal+2)/3});
     if(bound>rem){tag('B');++pruned;pop_node();}
     else if((mode==1||mode>=3)&&rem<=2){tag('C');closure();pop_node();}
     else if(mode>=2&&packing_bound(rem)>rem){tag('P');++pruned;++packed_prunes;pop_node();}
     else if(mode==5&&matching_impossible(rem)){tag('M');++pruned;pop_node();}
     else{
      bool use_tight=mode>=4&&tight(rem);
      int chk=pivot();bool any=false;
      for(int v:adj[chk])if(allowed(v)&&(!use_tight||eligible(v,rem))){any=true;break;}
      tag(use_tight?'T':any?'I':'N');
      if(any){f.phase=1;f.row=chk;f.next=0;f.pending=-1;}
      else pop_node();
     }
    }
    if(nodes-last_save>=checkpoint_every && !stack.empty()){save_state();last_save=nodes;}
   }else if(f.phase==1){
    if(f.row<0||f.row>=m||f.next>(int)adj[f.row].size())
     throw runtime_error("invalid branch cursor");
    if(f.next==(int)adj[f.row].size()){pop_node();continue;}
    int v=adj[f.row][f.next];
    int rem=W-(int)S.size();
    if(mode>=4&&tight(rem)&&!eligible(v,rem)){++f.next;continue;}
    if(allowed(v)){
     f.phase=2;f.pending=v;
     selected[v]=1;S.push_back(v);toggle(v);
     stack.push_back(Frame{v,0,-1,0,-1,{}});
    }else{
     if(!forbidden[v]){forbidden[v]=1;f.bans.push_back(v);}
     ++f.next;
    }
   }else{
    int v=f.pending;
    if(v<0||v>=n||selected[v])throw runtime_error("invalid child return cursor");
    if(!forbidden[v]){forbidden[v]=1;f.bans.push_back(v);}
    ++f.next;f.pending=-1;f.phase=1;
   }
  }
  finished=true;save_state();return true;
 }
};

int main(int argc,char**argv){
 if(argc<8){cerr<<"usage: binary graph W start_rep count_rep node_limit seconds mode(legacy|closure|packing|combined) [--hits]"<<endl;return 2;}
 ifstream f(argv[1]);int n,m,nroots;f>>n>>m>>nroots;
 if(!f||n<1||m<3||m%3||m>576||nroots<1||nroots>n){cerr<<"invalid base graph"<<endl;return 2;}
 vector<array<int,3>> cols(n);vector<vector<int>> adj(m);
 for(int i=0;i<n;++i)for(int j=0;j<3;++j){
  if(!(f>>cols[i][j])||cols[i][j]<j*(m/3)||cols[i][j]>=(j+1)*(m/3)){cerr<<"invalid row color"<<endl;return 2;}
  adj[cols[i][j]].push_back(i);
 }
 vector<int> roots(nroots);for(auto &v:roots){if(!(f>>v)||v<0||v>=n){cerr<<"invalid root"<<endl;return 2;}}
 int W=stoi(argv[2]),start=stoi(argv[3]),count=stoi(argv[4]);int64_t lim=stoll(argv[5]);double secs=stod(argv[6]);
 string mode=argv[7];if(mode!="legacy"&&mode!="closure"&&mode!="packing"&&mode!="combined"&&mode!="tight"&&mode!="matching"){cerr<<"invalid mode";return 2;}
 bool hits=false;string trace_path,checkpoint_path,graph_sha,engine_sha;int64_t checkpoint_every=1000000;
 for(int i=8;i<argc;++i){string token=argv[i];if(token=="--hits")hits=true;else if(token.rfind("--proof=",0)==0)trace_path=token.substr(8);
  else if(token.rfind("--checkpoint=",0)==0)checkpoint_path=token.substr(13);
  else if(token.rfind("--graph-sha256=",0)==0)graph_sha=token.substr(15);
  else if(token.rfind("--engine-sha256=",0)==0)engine_sha=token.substr(16);
  else if(token.rfind("--checkpoint-every=",0)==0)checkpoint_every=stoll(token.substr(19));
  else {cerr<<"invalid flag "<<token;return 2;}}
 if(W<1||start<0||count<1||start+count>nroots||lim<1||!std::isfinite(secs)||secs<=0)return 2;
 int imode=(mode=="legacy"?0:mode=="closure"?1:mode=="packing"?2:mode=="combined"?3:mode=="tight"?4:5);
 if(!checkpoint_path.empty()){
  if(count!=1||trace_path.empty()||hits||checkpoint_every<1){
   cerr<<"checkpoint requires count=1, --proof and no --hits";return 2;
  }
  try{
   ResumeSearch s(n,m,cols,adj);
   s.initialize(start,roots[start],W,imode,checkpoint_path,trace_path,graph_sha,engine_sha,checkpoint_every);
   bool complete=s.finished||s.advance(lim,secs);
   cout<<"{\"root_index\":"<<start<<",\"root\":"<<roots[start]<<",\"W\":"<<W
       <<",\"status\":\""<<(complete?"COMPLETE_ROOT":"PARTIAL_NOT_CERTIFIED")
       <<"\",\"nodes\":"<<s.nodes<<",\"nodes_this_run\":"<<s.nodes-s.start_nodes
       <<",\"resumed_from_nodes\":"<<s.start_nodes
       <<",\"pruned\":"<<s.pruned<<",\"circuits\":"<<s.terminal
       <<",\"nonminimal\":"<<s.nonminimal<<",\"packing_prunes\":"<<s.packed_prunes
       <<",\"closures\":"<<s.shortcuts<<",\"maxdepth\":"<<s.maxdepth
       <<",\"proof_bytes\":"<<s.proof_bytes
       <<",\"seconds\":"<<chrono::duration<double>(chrono::steady_clock::now()-s.started).count()
       <<"}"<<endl;
   return complete?0:3;
  }catch(exception const& exc){cerr<<"CHECKPOINT_ERROR: "<<exc.what()<<"\n";return 5;}
 }
 Search s(n,m,cols,adj);ofstream proof_file;
 if(!trace_path.empty()){if(count!=1){cerr<<"Proof requires count=1";return 2;}proof_file.open(trace_path,ios::binary);if(!proof_file){cerr<<"Unable to open proof";return 2;}s.proof=&proof_file;}
 for(int i=start;i<start+count;++i){s.run(roots[i],W,(mode=="legacy"?0:mode=="closure"?1:mode=="packing"?2:mode=="combined"?3:mode=="tight"?4:5),lim,secs,hits);
  if(proof_file.is_open()){proof_file.flush();if(!proof_file){cerr<<"Proof write failure";return 2;}}
  cout<<"{\"root_index\":"<<i<<",\"root\":"<<roots[i]<<",\"W\":"<<W
      <<",\"status\":\""<<(s.stop?"PARTIAL_NOT_CERTIFIED":"COMPLETE_ROOT")
      <<"\",\"nodes\":"<<s.nodes<<",\"pruned\":"<<s.pruned<<",\"circuits\":"<<s.terminal
      <<",\"nonminimal\":"<<s.nonminimal<<",\"packing_prunes\":"<<s.packed_prunes<<",\"closures\":"<<s.shortcuts<<",\"maxdepth\":"<<s.maxdepth
      <<",\"seconds\":"<<chrono::duration<double>(chrono::steady_clock::now()-s.started).count();
  if(hits){cout<<",\"hits\":[";for(int j=0;j<(int)s.hits.size();++j){if(j)cout<<",";cout<<"[";for(int k=0;k<(int)s.hits[j].size();++k){if(k)cout<<",";cout<<s.hits[j][k];}cout<<"]";}cout<<"]";}
  cout<<"}"<<endl;if(s.stop)return 3;
 }
}

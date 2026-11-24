// Independently implemented small proof checker for P=96-style 3-colour Tanner graphs.
// Correctness is local: every certificate tag is validated from graph/selected/banned,
// every internal node's child list is reconstructed. NOT a formally verified program.
// Tested against independent Python verifier and brute force on small instances.
#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>
using namespace std;
using Vec = array<uint64_t,9>;
struct Hash {
    size_t operator()(Vec const& a)const noexcept {
        uint64_t h=1469598103934665603ULL;
        for(auto x:a){h^=x;h*=1099511628211ULL;}
        return size_t(h);
    }
};
Vec vxor(Vec a, Vec const& b){for(int k=0;k<9;++k)a[k]^=b[k];return a;}
struct Checker {
 int n,m,h,W,root;
 vector<array<int,3>> cols;
 vector<Vec> vector_cols;
 vector<vector<int>> adj;
 unordered_map<Vec,vector<int>,Hash> by_col;
 vector<uint8_t> selected,forbidden;
 vector<int> S;
 Vec syn{};
 int oddtotal=0;
 array<int,3> odd{0,0,0};
 ifstream proof;
 uint64_t max_nodes,nodes=0,circuits=0,nonminimal=0;
 array<uint64_t,256> tags{};
 vector<vector<int>> hits;
 Checker(int n_,int m_,int W_,int root_,vector<array<int,3>> c,
         vector<vector<int>> a, string const& proofpath,uint64_t cap):
    n(n_),m(m_),h(m_/3),W(W_),root(root_),cols(move(c)),adj(move(a)),
    selected(n),forbidden(n),max_nodes(cap){
    proof.open(proofpath,ios::binary);if(!proof)throw runtime_error("proof file unavailable");
    vector_cols.assign(n,Vec{});
    for(int v=0;v<n;++v){for(int r:cols[v])vector_cols[v][r/64]^=1ULL<<(r%64);by_col[vector_cols[v]].push_back(v);}
    selected[root]=1;S.push_back(root);toggle(root);
 }
 bool allowed(int v)const{return v>root && !selected[v] && !forbidden[v];}
 void toggle(int v){for(int r:cols[v]){auto mask=1ULL<<(r%64);auto &w=syn[r/64];
    if(w&mask){w^=mask;--oddtotal;--odd[r/h];}
    else{w^=mask;++oddtotal;++odd[r/h];}
 }}
 int pivot()const{for(int k=0;k<(m+63)/64;++k)if(syn[k])return k*64+std::countr_zero(syn[k]);return -1;}
 bool is_circuit() const {
    vector<Vec> basis(m);
    int rank=0;
    for(int v:S){Vec x=vector_cols[v];
      while(true){int p=-1;
        for(int k=(m-1)/64;k>=0;--k)if(x[k]){p=k*64+63-std::countl_zero(x[k]);break;}
        if(p<0)break;
        if(!(basis[p][p/64]&(1ULL<<(p%64)))){basis[p]=x;++rank;break;}
        x=vxor(x,basis[p]);
      }
    }
    return rank==(int)S.size()-1;
 }
 void record(){
    // XOR/syndrome is verified again for C (closures may bypass toggle).
    Vec x{};for(int v:S)x=vxor(x,vector_cols[v]);
    if(x!=Vec{})throw runtime_error("invalid zero-syndrome candidate");
    if(is_circuit()){++circuits;auto y=S;sort(y.begin(),y.end());hits.push_back(move(y));}
    else ++nonminimal;
 }
 bool packing_proves_impossible(int rem)const{
    vector<uint8_t> blocked(m,0);int count=0;
    for(int r=0;r<m;++r){if(!(syn[r/64]&(1ULL<<(r%64))) || blocked[r])continue;
        ++count;if(count>rem)return true;
        bool legal=false;
        for(int v:adj[r])if(allowed(v)){legal=true;for(int row:cols[v])blocked[row]=1;}
        if(!legal)return true;
    }
    return false;
 }
 void closure(int rem){
    auto it=by_col.find(syn);
    if(it!=by_col.end())for(int v:it->second)if(allowed(v)){
        S.push_back(v);record();S.pop_back();
    }
    if(rem<2)return;
    int r=pivot();
    for(int v:adj[r])if(allowed(v)){
        Vec need=vxor(syn,vector_cols[v]);
        auto jt=by_col.find(need);if(jt==by_col.end())continue;
        for(int u:jt->second)if(u!=v && allowed(u)){
            S.push_back(v);S.push_back(u);record();S.pop_back();S.pop_back();
        }
    }
 }
 void dfs(){
    if(++nodes>max_nodes)throw runtime_error("verifier node limit: incomplete");
    auto c=proof.get();if(c==EOF)throw runtime_error("premature end of proof");
    char tag=(char)c;++tags[(uint8_t)c];
    if(oddtotal==0){if(tag!='Z')throw runtime_error("invalid zero-syndrome tag");record();return;}
    int rem=W-(int)S.size();
    if(rem<=0){if(tag!='L' && tag!='B')throw runtime_error("invalid exhausted-weight tag");
        // For B, independently ensure the bound > rem (true when any odd row remains).
        if(tag=='B' && max({odd[0],odd[1],odd[2],(oddtotal+2)/3})<=rem)
            throw runtime_error("invalid bound");
        return;
    }
    int lb=max({odd[0],odd[1],odd[2],(oddtotal+2)/3});
    if(lb>rem){if(tag!='B')throw runtime_error("invalid mandatory lower-bound tag");return;}
    if(tag=='P'){
        if(!packing_proves_impossible(rem))throw runtime_error("invalid packing prune");
        return;
    }
    if(tag=='C'){
        if(rem>2)throw runtime_error("closure used too early");
        closure(rem);return;
    }
    int r=pivot();
    if(r<0)throw runtime_error("nonzero syndrome without odd row");
    vector<int> children;for(int v:adj[r])if(allowed(v))children.push_back(v);
    if(children.empty()){
        if(tag!='N' && tag!='I')throw runtime_error("bad no-children tag");
        return;
    }
    if(tag!='I')throw runtime_error("internal branch omitted or pruned without proof");
    for(int v:children){
        selected[v]=1;S.push_back(v);toggle(v);
        dfs();
        toggle(v);S.pop_back();selected[v]=0;
        forbidden[v]=1;
    }
    for(int v:children)forbidden[v]=0;
 }
 void finish(){
    dfs();if(proof.peek()!=EOF)throw runtime_error("extra bytes in proof");
    sort(hits.begin(),hits.end());
    if(unique(hits.begin(),hits.end())!=hits.end())throw runtime_error("duplicate circuits");
 }
 void print(int ri)const{
    cout<<"{\"status\":\"VERIFIED_COMPLETE_ROOT\",\"root_index\":"<<ri
        <<",\"root\":"<<root<<",\"W\":"<<W<<",\"nodes\":"<<nodes
        <<",\"circuits\":"<<circuits<<",\"nonminimal\":"<<nonminimal
        <<",\"tags\":{\"I\":"<<tags['I']<<",\"B\":"<<tags['B']
        <<",\"P\":"<<tags['P']<<",\"C\":"<<tags['C']
        <<",\"Z\":"<<tags['Z']<<",\"N\":"<<tags['N']
        <<",\"L\":"<<tags['L']<<"},\"hits\":[";
    for(size_t i=0;i<hits.size();++i){if(i)cout<<',';cout<<'[';
       for(size_t j=0;j<hits[i].size();++j){if(j)cout<<',';cout<<hits[i][j];}cout<<']';
    }
    cout<<"]}\n";
 }
};
int main(int argc,char**argv){
 try{
    if(argc!=6)throw runtime_error("usage: fast_verifier graph proof root_index W max_nodes");
    ifstream f(argv[1]);int n,m,nr;if(!(f>>n>>m>>nr)||n<=0||m<=0||m>576||m%3||nr<1||nr>n)
        throw runtime_error("invalid graph header");
    vector<array<int,3>> cols(n);vector<vector<int>> adj(m);
    for(int v=0;v<n;++v)for(int j=0;j<3;++j){int row;
        if(!(f>>row)||row<j*(m/3)||row>=(j+1)*(m/3))throw runtime_error("bad edge");
        cols[v][j]=row;adj[row].push_back(v);
    }
    vector<int> roots(nr);vector<bool> seen(n,false);
    for(int& root:roots){if(!(f>>root)||root<0||root>=n||seen[root])throw runtime_error("bad root");seen[root]=true;}
    string extra;if(f>>extra)throw runtime_error("trailing graph input");
    int i=stoi(argv[3]),W=stoi(argv[4]);uint64_t cap=stoull(argv[5]);
    if(i<0||i>=nr||W<=0||cap<1)throw runtime_error("invalid arguments");
    Checker verifier(n,m,W,roots[i],move(cols),move(adj),argv[2],cap);
    verifier.finish();verifier.print(i);return 0;
 }catch(exception const& e){cerr<<"NOT_CERTIFIED: "<<e.what()<<"\n";return 4;}
}

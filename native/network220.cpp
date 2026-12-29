// Directed endpoint network. All coordinates and station distances are metres.
#include <algorithm>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <queue>
#include <set>
#include <stdexcept>
#include <vector>
using namespace std;
struct Point {double x,y;};
double dist(Point a,Point b){return hypot(b.x-a.x,b.y-a.y);}
struct Edge{
    vector<Point> p;
    vector<double> chain;
    int from,to;
    Point at(double s) const {
        if(s<=0)return p.front();
        if(s>=chain.back())return p.back();
        auto j=upper_bound(chain.begin(),chain.end(),s)-chain.begin();
        double t=(s-chain[j-1])/(chain[j]-chain[j-1]);
        return {lerp(p[j-1].x,p[j].x,t),lerp(p[j-1].y,p[j].y,t)};
    }
};
void require(bool ok,const char* why){if(!ok)throw runtime_error(why);}
int main(){
 try{
    int count;double snap,interval,width;
    require(bool(cin>>count>>snap>>interval>>width)&&count>0&&count<=5000&&snap>=0&&interval>0&&width>0&&isfinite(width+snap+interval),"invalid dimensions");
    vector<Edge> edges(count);vector<Point> nodes;
    auto id=[&](Point p){
        int best=-1;
        for(int i=0;i<int(nodes.size());++i)if(dist(nodes[i],p)<=snap){
            require(best<0,"ambiguous endpoint");best=i;
        }
        if(best<0){best=int(nodes.size());nodes.push_back(p);}
        return best;
    };
    set<pair<int,int>> seen;size_t points=0;
    for(auto& e:edges){
        int n;require(bool(cin>>n)&&n>=2&&(points+=n)<=2000000,"invalid point count");
        e.p.resize(n);
        for(auto& p:e.p)require(bool(cin>>p.x>>p.y)&&isfinite(p.x)&&isfinite(p.y),"invalid point");
        e.from=id(e.p.front());e.to=id(e.p.back());
        require(e.from!=e.to&&seen.emplace(e.from,e.to).second,"loop or duplicate reach");
        e.p.front()=nodes[e.from];e.p.back()=nodes[e.to];
        e.chain.push_back(0);
        for(int i=1;i<n;++i){
            double len=dist(e.p[i-1],e.p[i]);require(isfinite(len)&&len>1e-9,"collapsed segment");
            e.chain.push_back(e.chain.back()+len);
        }
    }
    vector<vector<int>> adj(nodes.size());vector<int> degree(nodes.size());
    for(int i=0;i<count;++i){adj[edges[i].from].push_back(i);++degree[edges[i].to];}
    queue<int> available;vector<int> order;
    for(int i=0;i<int(nodes.size());++i)if(!degree[i])available.push(i);
    while(!available.empty()){
        int u=available.front();available.pop();
        for(int j:adj[u]){order.push_back(j);if(--degree[edges[j].to]==0)available.push(edges[j].to);}
    }
    require(int(order.size())==count,"directed cycle");
    cout<<setprecision(17);
    int total=0;
    for(int i:order){
        auto& e=edges[i];double length=e.chain.back();
        cout<<"E "<<i<<" "<<e.from<<" "<<e.to<<" "<<length<<"\n";
        for(double s=min(length,interval)/2;s<length;s+=interval){
            require(++total<=100000,"section limit");
            double window=min(interval*.2,width*.15);
            Point a=e.at(s-window),b=e.at(s+window),c=e.at(s);
            double n=dist(a,b);require(n>1e-9,"undefined direction");
            double x=(a.y-b.y)*width/(2*n),y=(b.x-a.x)*width/(2*n);
            cout<<"S "<<i<<" "<<s<<" "<<c.x+x<<" "<<c.y+y<<" "<<c.x-x<<" "<<c.y-y<<"\n";
        }
    }
 }catch(exception& e){cerr<<e.what();return 1;}
}

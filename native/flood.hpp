#pragma once
#include "dynamic.hpp"
#include "section.hpp"
namespace hydro::dynamic {
// Exact stage intervals for piecewise linear ground. The two endpoints are
// vertical walls only when the caller has explicitly enabled that closure.
struct Zone {
    struct Knot {double z,a,t,p,dt,dp;};
    double start,n;
    std::vector<Knot> knots;
    void add(double dx,double l,double r){
        if(l==r){if(dx>0)knots.push_back({l,0,dx,dx,0,0});return;}
        if(l>r)std::swap(l,r);
        double d=r-l,b=dx/d,c=std::hypot(dx,d)/d;
        knots.push_back({l,0,0,0,b,c});
        knots.push_back({r,0,0,0,-b,-c});
    }
    void prepare(){
        check(!knots.empty(),"empty Manning zone");
        std::sort(knots.begin(),knots.end(),[](auto& a,auto& b){return a.z<b.z;});
        Knot prev{knots[0].z};
        for(auto& k:knots){
            double h=k.z-prev.z;
            k.a=prev.a+h*(prev.t+.5*prev.dt*h);
            k.t+=prev.t+prev.dt*h;k.p+=prev.p+prev.dp*h;
            k.dt+=prev.dt;k.dp+=prev.dp;prev=k;
        }
    }
    void accumulate(double stage,double& area,double& width,double& conveyance)const{
        auto it=std::lower_bound(knots.begin(),knots.end(),stage,[](auto& k,double s){return k.z<s;});
        if(it==knots.begin())return;
        auto& k=*--it;
        double d=stage-k.z,a=k.a+d*(k.t+.5*k.dt*d),p=k.p+d*k.dp;
        if(a<=0||p<=0)return;
        area+=a;width+=k.t+d*k.dt;
        conveyance+=a*std::cbrt((a/p)*(a/p))/n;
    }
};
struct FloodProfile {
    std::vector<Zone> zones;
    bool walls=false;
    void build(const std::vector<hydro::Point>& p){
        check(!zones.empty()&&zones.front().start==p.front().x&&zones.back().start<p.back().x,"Manning extent");
        for(size_t i=0;i<zones.size();++i)
            check(zones[i].n>0&&(!i||zones[i].start>zones[i-1].start),"Manning order or n");
        size_t j=0;
        for(size_t i=1;i<p.size();++i){
            auto a=p[i-1],b=p[i];check(b.x>=a.x,"reversed station");
            while(j+1<zones.size()&&zones[j+1].start<=a.x)++j;
            while(j+1<zones.size()&&zones[j+1].start<b.x){
                double x=zones[j+1].start;
                double h=std::lerp(a.z,b.z,(x-a.x)/(b.x-a.x));
                zones[j++].add(x-a.x,a.z,h);a={x,h};
            }
            zones[j].add(b.x-a.x,a.z,b.z);
        }
        if(walls){
            zones.front().knots.push_back({p.front().z,0,0,0,0,1});
            zones.back().knots.push_back({p.back().z,0,0,0,0,1});
        }
        for(auto& z:zones)z.prepare();
    }
};
struct Line { double b=0,k=0; };
struct TailCurve {
    std::vector<hydro::Point> nodes; // x = elevation, z = flow
    Line linearize(double stage)const{
        auto i=std::lower_bound(nodes.begin()+1,nodes.end(),stage,[](auto a,double h){return a.x<h;});
        if(i==nodes.end())--i;
        auto a=*(i-1);double slope=(i->z-a.z)/(i->x-a.x);
        return {a.z+(stage-a.x)*slope,slope};
    }
};
}

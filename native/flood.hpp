#pragma once
#include "dynamic.hpp"
#include "section.hpp"
namespace hydro::dynamic {
// Exact stage intervals for piecewise linear ground. The two endpoints are
// vertical walls only when the caller has explicitly enabled that closure.
struct Zone {
    struct Knot {double z,a,t,p,dt,dp,integral=0;};
    double start,n;
    std::vector<Knot> knots;
    struct Edge {double dx,l,r;};
    bool separate=false;
    double wallL=0,wallR=0,maxRoof=-1e100;
    std::vector<Edge> edges;
    std::vector<double> correction;
    double origin=0,interval=0;
    double conveyanceAt(double h,double base)const{
        if(!separate)return base;
        if(correction.empty())return h<=maxRoof?components(h):base;
        double pos=(h-origin)/interval;
        if(pos<0||pos>=correction.size()-1)return base;
        size_t i=static_cast<size_t>(pos);
        return std::max(0.,base*std::lerp(correction[i],correction[i+1],pos-i));
    }
    // Split only on dry ridges of a declared floodplain. Keep the main channel composite.
    double components(double h)const{
        double a=0,p=std::max(0.,h-wallL),sum=0;
        auto flush=[&](){if(a>0&&p>0)sum+=a*std::cbrt((a/p)*(a/p))/n;a=p=0;};
        for(auto e:edges){
            if(e.l>=h)flush();
            double lo=std::min(e.l,e.r),hi=std::max(e.l,e.r);
            if(lo>=h)continue;
            double frac=hi<=h?1.:(h-lo)/(hi-lo);
            a+=.5*e.dx*frac*((h-lo)+std::max(0.,h-hi));
            p+=frac*std::hypot(e.dx,hi-lo);
        }
        p+=std::max(0.,h-wallR);flush();return sum;
    }
    void add(double dx,double l,double r){
        if(separate){
            if(!edges.empty()&&edges.back().l<=l&&l>=r)maxRoof=std::max(maxRoof,l);
            edges.push_back({dx,l,r});
        }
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
            k.integral=prev.integral+h*(prev.a+h*(.5*prev.t+h*prev.dt/6));
            k.a=prev.a+h*(prev.t+.5*prev.dt*h);
            k.t+=prev.t+prev.dt*h;k.p+=prev.p+prev.dp*h;
            k.dt+=prev.dt;k.dp+=prev.dp;prev=k;
        }
    }
    void accumulate(double stage,double& area,double& width,double& conveyance,double* perimeter=nullptr,double* integral=nullptr)const{
        auto it=std::lower_bound(knots.begin(),knots.end(),stage,[](auto& k,double s){return k.z<s;});
        if(it==knots.begin())return;
        auto& k=*--it;
        double d=stage-k.z,a=k.a+d*(k.t+.5*k.dt*d),p=k.p+d*k.dp;
        if(a<=0||p<=0)return;
        if(integral)*integral+=k.integral+d*(k.a+d*(.5*k.t+d*k.dt/6));
        if(perimeter)*perimeter+=p;
        area+=a;width+=k.t+d*k.dt;
        conveyance+=conveyanceAt(stage,a*std::cbrt((a/p)*(a/p))/n);
    }
};
struct FloodProfile {
    std::vector<Zone> zones;
    bool walls=false,bankComponents=false;
    double tableStep=0;
    void build(const std::vector<hydro::Point>& p){
        check(!zones.empty()&&zones.front().start==p.front().x&&zones.back().start<p.back().x,"Manning extent");
        for(size_t i=0;i<zones.size();++i)
            check(zones[i].n>0&&(!i||zones[i].start>zones[i-1].start),"Manning order or n");
        if(bankComponents&&zones.size()==3){
            for(int i:{0,2}){
                auto& z=zones[i];z.separate=true;
                z.wallL=walls&&i==0?p.front().z:1e100;
                z.wallR=walls&&i==2?p.back().z:1e100;
            }
        }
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
        for(auto& z:zones){
            z.prepare();
            if(z.separate&&tableStep>0&&z.maxRoof>z.knots.front().z){
                double bed=std::min_element(p.begin(),p.end(),[](auto a,auto b){return a.z<b.z;})->z;
                z.origin=bed+std::floor((z.knots.front().z-bed)/tableStep)*tableStep;
                z.interval=tableStep;
                check((z.maxRoof-z.origin)/tableStep<=4096,"bank table budget");
                z.separate=false;
                for(int i=0;i<=std::ceil((z.maxRoof-z.origin)/tableStep);++i){
                    double h=z.origin+i*tableStep,a=0,t=0,k=0;
                    z.accumulate(h,a,t,k);
                    z.correction.push_back(h<=z.maxRoof&&k>1e-10?z.components(h)/k:1.);
                }
                z.separate=true;
            }
        }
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

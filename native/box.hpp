#pragma once
#include "dynamic.hpp"
#include "flood.hpp"
namespace hydro::dynamic {
// Implicit box scheme. Linearized discharge at each section is b + k * delta(stage).

struct XS {
    double dx,z,n,w;
    std::vector<hydro::Point> profile;
    double H,Q,oldA,oldQ;
    FloodProfile flood;
    Line discharge,back;
    struct Props { double A,T,F,S,fr; };
    Props at(double stage,double flow)const{
        double h=stage-z;
        check(h>1e-6,"box requires wet section");
        double a=h*w,t=w,r=a/(w+2*h);
        if(!flood.zones.empty()){
            check(flood.walls||stage<=std::min(profile.front().z,profile.back().z),"beyond surveyed ends");
            double k=0;a=t=0;
            for(auto& part:flood.zones)part.accumulate(stage,a,t,k);
            check(k>0&&a>1e-8&&t>0,"dry compound section");
            return {a,t,flow*flow/a,flow*std::abs(flow)/(k*k),std::abs(flow/a)*sqrt(t/(g*a))};
        }
        if(!profile.empty()){
            auto u=hydro::wet_section(profile,stage);
            check(u.area>1e-8&&u.width>0&&!u.open_left&&!u.open_right,"section dry or overbank");
            a=u.area;t=u.width;r=u.radius;
        }
        double v=flow/a;
        return {a,t,flow*v,n*n*v*std::abs(v)/pow(r,4./3),std::abs(v)*sqrt(t/(g*a))};
    }
};
struct Branch {int down;std::vector<XS> xs;double volume=0,exit=0;TailCurve rating;};
struct Box {
    std::vector<Branch> net;
    double limit,power,transition;
    bool areaWeighted=false,adaptive=false;
    int iterations=0;
    double momentum(const XS& a,const XS& b,const XS::Props& l,const XS::Props& r,
                    double dh,double q,double dt)const{
        double fr=(l.fr+r.fr)/2;
        double sigma=limit>0?std::max(0.,1-pow(fr/limit,power)):1;
        if(limit>0)sigma=std::min(sigma,1/(1+pow(fr/transition,power)));
        // Integrate the friction force A*Sf over the reach before normalizing.
        double sf=areaWeighted?(l.A*l.S+r.A*r.S)/(l.A+r.A):(l.S+r.S)*.5;
        return sigma*((q-a.oldQ-b.oldQ)*a.dx/(2*dt)+r.F-l.F)
              +g*(l.A+r.A)*.5*(dh+a.dx*sf);
    }
    void eliminate(XS& a,XS& b,double dt)const{
        auto l=a.at(a.H,a.Q),r=b.at(b.H,b.Q);
        double f=a.dx/(2*dt),res=f*(l.A+r.A-a.oldA-b.oldA)+b.Q-a.Q;
        double dh=b.H-a.H,q=a.Q+b.Q;
        double m=momentum(a,b,l,r,dh,q,dt);
        double e=1e-7;
        double mh=(momentum(a,b,a.at(a.H+e,a.Q),r,dh-e,q,dt)-m)/e;
        double mq=(momentum(a,b,a.at(a.H,a.Q+e),r,dh,q+e,dt)-m)/e;
        double nh=(momentum(a,b,l,b.at(b.H+e,b.Q),dh+e,q,dt)-m)/e;
        double nq=(momentum(a,b,l,b.at(b.H,b.Q+e),dh,q+e,dt)-m)/e;
        auto [c,k]=a.discharge;
        double u=c-res,v=k-f*l.T,y=-f*r.T;
        double den=mh+mq*k+nq*v;
        check(std::abs(den)>1e-12,"singular box pivot");
        a.back={(-m-mq*c-nq*u)/den,(-nh-nq*y)/den};
        b.discharge={u+v*a.back.b,y+v*a.back.k};
    }
    void step(double dt,const std::vector<double>& in,const std::vector<double>& tail){
        for(auto& r:net)for(auto& x:r.xs){x.oldA=x.at(x.H,x.Q).A;x.oldQ=x.Q;}
        for(int it=0;it<64;++it){
            ++iterations;
            for(size_t i=0;i<net.size();++i){
                auto& x=net[i].xs.front();
                x.discharge={in[i]-x.Q,0};
            }
            for(auto& r:net){
                for(size_t j=1;j<r.xs.size();++j)eliminate(r.xs[j-1],r.xs[j],dt);
                if(r.down>=0){
                    auto& head=net[r.down].xs.front();
                    auto& end=r.xs.back();
                    head.discharge.b+=end.Q+end.discharge.b+end.discharge.k*(head.H-end.H);
                    head.discharge.k+=end.discharge.k;
                }
            }
            double err=0;
            for(size_t i=net.size();i-->0;){
                auto& r=net[i];
                double h=r.down<0?tail[i]:net[r.down].xs.front().H;
                auto& end=r.xs.back();
                double d=h-end.H;
                if(!r.rating.nodes.empty()){
                    auto curve=r.rating.linearize(end.H);
                    double pivot=curve.k-end.discharge.k;
                    check(std::abs(pivot)>1e-12,"rating pivot");
                    d=(end.Q+end.discharge.b-curve.b)/pivot;
                }
                for(size_t j=r.xs.size();j-->0;){
                    auto& x=r.xs[j];
                    if(j+1<r.xs.size())d=x.back.b+x.back.k*d;
                    double dq=x.discharge.b+x.discharge.k*d;
                    check(std::isfinite(d)&&std::isfinite(dq),"box divergence");
                    double relax=limit>0&&it<2?.75:1.;
                    x.Q+=relax*dq;x.H+=relax*d;
                    err=std::max({err,std::abs(d),std::abs(dq)});
                }
            }
            if(err<1e-7){
                for(auto& r:net)if(!r.rating.nodes.empty()){
                    auto h=r.xs.back().H;
                    check(h>=r.rating.nodes.front().x&&h<=r.rating.nodes.back().x,"tail rating exceeded");
                }
                return;
            }
        }
        throw std::runtime_error("box did not converge");
    }
};
}

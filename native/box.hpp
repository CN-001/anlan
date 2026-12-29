#pragma once
#include "dynamic.hpp"
#include "exchange.hpp"
#include "forcing210.hpp"
#include <sstream>
namespace hydro::dynamic {
// Implicit box scheme. Linearized discharge at each section is b + k * delta(stage).

struct Barrel215 {
    double width{},height{},length{},rough{},loss{},up{},down{};
    int barrels{};double deck{},weir{};
    double residual(double a,double b,double q)const{
        double depth=std::clamp(std::max(a-up,b-down),1.e-5,height);
        double area=depth*width;
        double radius=area/(width+2*depth+(depth==height?width:0));
        double k=loss+2*g*length*rough*rough/std::pow(radius,4./3);
        double v=(q-weir213(a,b,deck,weir).q)/(barrels*area);
        return std::max(b,down)-std::max(a,up)+k*v*std::hypot(v,1.e-6)/(2*g);
    }
};
struct XS {
    Barrel215 barrel;
    double dx,z,n,w;
    std::vector<hydro::Point> profile;
    double H,Q,oldA,oldQ;
    FloodProfile flood;
    Lateral side;
    double lateral=0;
    std::vector<SideControl> controls;
    double clock=0;
    std::pair<double,double> external()const{
        double q=lateral,d=0;
        for(auto& item:controls)if(item.kind){
            auto [flow,slope]=item.flux(H,clock);q+=flow;d+=slope;
        }
        return {q,d};
    }
    bool activeMomentum=false;
    int firstZone=0;
    double pondArea()const{
        double a=0;for(auto& p:side.ponds)a+=p.state(p.level).a;return a;
    }
    Line discharge,back;
    struct Length {double left=1,right=1;} lengths;
    struct Storage {double a,t;};
    Storage storage(double h,Length scale)const{
        if(scale.left==1&&scale.right==1){auto u=at(h,Q);return {flood.zones.empty()?u.A:u.stored,u.T};}
        double area=0,width=0;
        for(size_t i=0;i<flood.zones.size();++i){
            double a=0,t=0,k=0;
            flood.zones[i].accumulate(h,a,t,k);
            double f=i+firstZone==0?scale.left:i+firstZone==2?scale.right:1;
            area+=a*f;width+=t*f;
        }
        return {area,width};
    }
    double oldH;

    struct Props { double A,T,F,S,fr,K=0,beta=1,left=0,right=0,stored=0,alpha=1; };
    double momentumStep=0;
    Props at(double stage,double flow)const{
        auto u=exact(stage,flow);
        if(momentumStep<=0)return u;
        // Interpolate momentum coefficients only. Storage and its derivative stay exact.
        double pos=(stage-z)/momentumStep;
        double lo=z+std::floor(pos)*momentumStep,hi=lo+momentumStep;
        if(lo<=z+1e-6||(!flood.walls&&hi>std::min(profile.front().z,profile.back().z)))return u;
        auto a=exact(lo,flow),b=exact(hi,flow);
        double f=(stage-lo)/momentumStep;
        u.fr=std::lerp(a.fr,b.fr,f);
        u.K=std::lerp(a.K,b.K,f);
        u.S=flow*std::abs(flow)/(u.K*u.K);
        u.alpha=std::lerp(a.alpha,b.alpha,f);
        u.beta=std::lerp(a.beta,b.beta,f);
        u.left=std::lerp(a.left,b.left,f);u.right=std::lerp(a.right,b.right,f);
        return u;
    }
    Props exact(double stage,double flow)const{
        double h=stage-z;
        check(h>1e-6,"box requires wet section");
        double a=h*w,t=w,r=a/(w+2*h);
        if(!flood.zones.empty()){
            check(flood.walls||stage<=std::min(profile.front().z,profile.back().z),"beyond surveyed ends");
            double k=0;a=t=0;
            double flux=0,third=0,left=0,right=0;
            for(auto& part:flood.zones){
                double da=0,dk=0;
                part.accumulate(stage,da,t,dk);a+=da;k+=dk;
                if(&part==&flood.zones.front())left=dk;
                if(&part==&flood.zones.back())right=dk;
                if(da>0){flux+=dk*dk/da;third+=dk*dk*dk/(da*da);}
            }
            double stored=a;
            if(!side.limits.empty()){
                auto active=side.active(stage,flood);
                a=active.a;k=active.k;
                check(active.t>0,"inactive cross section");
                check(a>1e-8&&k>0,"no effective flow area");
                return {a,t,flow*flow/a,flow*std::abs(flow)/(k*k),std::abs(flow/a)*sqrt(active.t/(g*a)),k,activeMomentum?a*active.m2/(k*k):1,0,0,stored,a*a*active.m3/(k*k*k)};
            }
            check(k>0&&a>1e-8&&t>0,"dry compound section");
            return {a,t,flow*flow/a,flow*std::abs(flow)/(k*k),std::abs(flow/a)*sqrt(t/(g*a)),k,a*flux/(k*k),left/k,right/k,stored,a*a*third/(k*k*k)};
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
struct Branch {int down;std::vector<XS> xs;double volume=0,exit=0;TailCurve rating;double slope=0;};
struct Box {
    std::vector<Branch> net;
    double limit,power,transition;
    bool areaWeighted=false,adaptive=false;
    bool harmonic=false,arithmetic=false,commonBeta=false,sharedHead=false,energy=false,localLoss=false,weightedLoss=false;
    bool parallelPaths=false,balanced=false,geometric=false,exchange=false,split=false;int iterations=0;bool partition=false;
    double momentum(const XS& a,const XS& b,const XS::Props& l,const XS::Props& r,
                    double dh,double q,double dt)const{
        double fr=(l.fr+r.fr)/2;
        double sigma=limit>0?std::max(0.,1-pow(fr/limit,power)):1;
        if(limit>0)sigma=std::min(sigma,1/(1+pow(fr/transition,power)));
        // Integrate the friction force A*Sf over the reach before normalizing.
        double sf=areaWeighted?(l.A*l.S+r.A*r.S)/(l.A+r.A):(l.S+r.S)*.5;
        if(geometric){
            double wl=std::sqrt(l.A),wr=std::sqrt(r.A);
            // Reduced sensitivity to abrupt changes in area, retaining the geometric pressure term.
            double ul=balanced?std::sqrt(wl):wl,ur=balanced?std::sqrt(wr):wr;
            sf=(ul*l.S+ur*r.S)/(ul+ur);
            if(balanced){
                double meanRoot=.5*(wl+wr);
                if(a.flood.bankComponents){
                    // Experimental partial reach-length correction, global for the entire case.
                    auto deviation=[&](const XS::Props& x){
                        return (a.lengths.left-1)*x.left+(a.lengths.right-1)*x.right;
                    };
                    double correction=(ul*l.S*deviation(l)+ur*r.S*deviation(r))/(ul+ur);
                    if(parallelPaths){
                        // Parallel flow paths with equal head drop have K_eff=sum(K_i/sqrt(L_i/Lc)).
                        auto scale=[&](const XS::Props& x){
                            double fac=1+x.left*(1/std::sqrt(a.lengths.left)-1)+x.right*(1/std::sqrt(a.lengths.right)-1);
                            return 1/(fac*fac)-1;
                        };
                        double corr=(ul*l.S*scale(l)+ur*r.S*scale(r))/(ul+ur);
                        sf+=.25*(correction-corr)+3*corr/64;
                    }else sf+=.25*correction;
                }
                if(localLoss){
                    double diff=energy?(r.alpha*r.F/r.A-l.alpha*l.F/l.A):weightedLoss?(r.beta*r.F/r.A-l.beta*l.F/l.A):r.F/r.A-l.F/l.A;
                    if(sharedHead){
                        // Isolate velocity-head change from redistribution between zones.
                        diff=(harmonic?2*l.alpha*r.alpha/std::max(1e-12,l.alpha+r.alpha):arithmetic?.5*(l.alpha+r.alpha):commonBeta?std::sqrt(l.beta*r.beta):std::sqrt(l.alpha*r.alpha))*(r.F/r.A-l.F/l.A);
                        if(q<0)diff=-diff;
                    }
                    double loss=(diff>0?.1:.3)*std::abs(diff)/(2*g);
                    dh+=std::copysign(loss,q);
                }
                return sigma*((q-a.oldQ-b.oldQ)*a.dx/(2*dt)+r.beta*r.F-l.beta*l.F)
                     +g*meanRoot*meanRoot*(dh+a.dx*sf);
            }
            return sigma*((q-a.oldQ-b.oldQ)*a.dx/(2*dt)+r.F-l.F)
                 +g*wl*wr*(dh+a.dx*sf);
        }
        double dx=a.dx;
        if(partition)dx*=1+.5*((a.lengths.left-1)*(l.left+r.left)+(a.lengths.right-1)*(l.right+r.right));
        return sigma*((q-a.oldQ-b.oldQ)*dx/(2*dt)+(partition?r.beta*r.F-l.beta*l.F:r.F-l.F))
              +g*(l.A+r.A)*.5*(dh+dx*sf);
    }
    double residual=0;
    void eliminate(XS& a,XS& b,double dt){
        auto l=a.at(a.H,a.Q),r=b.at(b.H,b.Q);
        double f=a.dx/(2*dt),res=f*(l.A+r.A-a.oldA-b.oldA)+b.Q-a.Q;
        if(exchange){
            res=f*(l.stored+r.stored-a.oldA-b.oldA)+b.Q-a.Q;
            if(geometric){
                auto u=a.storage(a.H,a.lengths),v=b.storage(b.H,a.lengths);
                res=f*(u.a+v.a-a.storage(a.oldH,a.lengths).a-b.storage(b.oldH,a.lengths).a-a.pondArea()-b.pondArea())+b.Q-a.Q;
                l.T=u.t;r.T=v.t;
            }
            for(auto& p:a.side.ponds){auto u=p.trial(a.H,dt);res+=f*u.a;l.T+=u.t;}
            for(auto& p:b.side.ponds){auto u=p.trial(b.H,dt);res+=f*u.a;r.T+=u.t;}
        }else if(a.lengths.left!=1||a.lengths.right!=1){
            auto u=a.storage(a.H,a.lengths),v=b.storage(b.H,a.lengths);
            res=f*(u.a+v.a-a.storage(a.oldH,a.lengths).a-b.storage(b.oldH,a.lengths).a)+b.Q-a.Q;
            l.T=u.t;r.T=v.t;
        }
        auto [source,derivative]=a.external();
        res-=source;
        double dh=b.H-a.H,q=a.Q+b.Q;
        auto law=[&](double h,double z,double flow){
            return a.barrel.residual(h,z,.5*flow);
        };
        double m=a.barrel.barrels?law(a.H,b.H,q):momentum(a,b,l,r,dh,q,dt);
        if(exchange){
            double massScale=1+std::abs(a.Q)+std::abs(b.Q);
            double forceScale=1+g*(l.A+r.A)*(1+std::abs(dh))+std::abs(l.F)+std::abs(r.F);
            check(std::isfinite(res)&&std::isfinite(m),"nonfinite box residual");
            residual=std::max({residual,std::abs(res)/massScale,std::abs(m)/(a.barrel.barrels?1.:forceScale)});
        }
        double e=1e-7;
        double mh=(momentum(a,b,a.at(a.H+e,a.Q),r,dh-e,q,dt)-m)/e;
        double mq=(momentum(a,b,a.at(a.H,a.Q+e),r,dh,q+e,dt)-m)/e;
        double nh=(momentum(a,b,l,b.at(b.H+e,b.Q),dh+e,q,dt)-m)/e;
        double nq=(momentum(a,b,l,b.at(b.H,b.Q+e),dh,q+e,dt)-m)/e;
        if(a.barrel.barrels){
            mh=(law(a.H+e,b.H,q)-m)/e;nh=(law(a.H,b.H+e,q)-m)/e;
            mq=nq=(law(a.H,b.H,q+e)-m)/e;
        }
        auto [c,k]=a.discharge;
        double u=c-res,v=k-f*l.T+derivative,y=-f*r.T;
        double den=mh+mq*k+nq*v;
        check(std::abs(den)>1e-12,"singular box pivot");
        a.back={(-m-mq*c-nq*u)/den,(-nh-nq*y)/den};
        b.discharge={u+v*a.back.b,y+v*a.back.k};
    }
    void step(double dt,const std::vector<double>& in,const std::vector<double>& tail,bool commit=true){
        for(auto& r:net)for(auto& x:r.xs){x.oldH=x.H;auto prop=x.at(x.H,x.Q);x.oldA=exchange?prop.stored+x.pondArea():prop.A;x.oldQ=x.Q;}
        size_t worstReach=0,worstCell=0;
        double lastDH=0,lastDQ=0;
        for(int it=0;it<64;++it){
            ++iterations;residual=0;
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
                if(r.slope>0){
                    auto flow=[&](double h){return end.at(h,0).K*std::sqrt(r.slope);};
                    double f=flow(end.H),pivot=(flow(end.H+1e-6)-f)/1e-6-end.discharge.k;
                    check(std::abs(pivot)>1e-12,"normal depth pivot");
                    d=(end.Q+end.discharge.b-f)/pivot;
                }else if(!r.rating.nodes.empty()){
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
                    double relax=x.flood.bankComponents&&it>2&&residual>1e-8?.5:split&&it>3?.5:limit>0&&it<2?.75:1.;
                    if(exchange&&d<0&&x.H+relax*d<=x.z+1e-6)
                        relax=std::min(relax,.8*(x.H-x.z-1e-6)/(-d));
                    x.Q+=relax*dq;x.H+=relax*d;
                    if(std::max(std::abs(d),std::abs(dq))>err){
                        worstReach=i;worstCell=j;lastDH=d;lastDQ=dq;
                    }
                    err=std::max({err,std::abs(d),std::abs(dq)});
                }
            }
            if(err<((split||exchange)?1e-9:1e-7)&&(!exchange||residual<1e-7)){
                for(auto& r:net)if(!r.rating.nodes.empty()){
                    auto h=r.xs.back().H;
                    check(h>=r.rating.nodes.front().x&&h<=r.rating.nodes.back().x,"tail rating exceeded");
                }
                if(exchange&&commit)for(auto& r:net)for(auto& x:r.xs)
                    for(auto& p:x.side.ponds)p.level=p.trial(x.H,dt).h;
                return;
            }
        }
        std::ostringstream details;
        details<<"box did not converge: reach="<<worstReach+1<<" section="<<worstCell+1
               <<" dt_s="<<dt<<" dH_m="<<lastDH<<" dQ_m3s="<<lastDQ;
        if(exchange)details<<" normalized_residual="<<residual;
        throw std::runtime_error(details.str());
    }
};
}

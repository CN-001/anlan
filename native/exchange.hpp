#pragma once
#include "flood.hpp"
namespace hydro::dynamic {
// Storage per metre of reach. Backward Euler exchange is monotone in pond stage.
// No member changes during Newton trials. Commit only after network acceptance.
struct Pocket {
    Zone terrain{0,1,{}};
    double crest,level,coefficient,floor=0;
    struct State {double h,a,t;};
    State state(double h) const {
        double a=0,t=0,k=0;terrain.accumulate(h,a,t,k);
        return {h,a,t};
    }
    State trial(double river,double dt) const {
        auto old=state(level);
        if(dt==0||std::max(level,river)<=crest)return {level,old.a,0};
        auto head=[&](double h){double d=std::max(0.,h-crest);return d*std::sqrt(d);};
        double lo=std::min(level,river),hi=std::max(level,river);
        double target=old.a+dt*coefficient*head(river);
        for(int i=0;i<52;++i){
            double mid=(lo+hi)*.5;
            if(state(mid).a+dt*coefficient*head(mid)<target)lo=mid;else hi=mid;
        }
        auto y=state((lo+hi)*.5);
        double slope=1.5*dt*coefficient;
        double den=y.t+slope*std::sqrt(std::max(0.,y.h-crest));
        y.t=den>0?y.t*slope*std::sqrt(std::max(0.,river-crest))/den:0;
        return y;
    }
};
struct Lateral {
    struct Limit {double x,z;bool permanent;};
    std::vector<Limit> limits;
    std::vector<FloodProfile> masks;
    std::vector<Pocket> ponds;
    double transition=.1;
    // Active limits cut the cross section without creating a vertical wet perimeter.
    void prepare(const std::vector<hydro::Point>& pts,const FloodProfile& full,bool preserve=false){
        if(limits.empty())return;
        check(limits.size()==2,"two bank limits required");
        for(int mask=1;mask<=3;++mask){
            double lo=mask&1?limits[0].x:pts.front().x;
            double hi=mask&2?limits[1].x:pts.back().x;
            check(lo>=pts.front().x&&hi<=pts.back().x&&hi>lo,"ineffective extent");
            std::vector<hydro::Point> cut;
            auto push=[&](double x,double z){
                if(cut.empty()||cut.back().x!=x||cut.back().z!=z)cut.push_back({x,z});
            };
            for(size_t i=1;i<pts.size();++i){
                auto a=pts[i-1],b=pts[i];
                if(b.x<lo||a.x>hi)continue;
                if(a.x==b.x){push(a.x,a.z);push(b.x,b.z);continue;}
                for(double x:{std::max(lo,a.x),std::min(hi,b.x)})
                    push(x,std::lerp(a.z,b.z,(x-a.x)/(b.x-a.x)));
            }
            FloodProfile part;
            for(size_t i=0;i<full.zones.size();++i){
                auto& z=full.zones[i];
                if(z.start>=hi||(i+1<full.zones.size()&&full.zones[i+1].start<=lo))continue;
                part.zones.push_back({std::max(lo,z.start),z.n,{}});
                if(preserve&&z.separate){
                    auto& cutzone=part.zones.back();cutzone.separate=true;
                    cutzone.wallL=lo==pts.front().x?z.wallL:1e100;
                    cutzone.wallR=hi==pts.back().x?z.wallR:1e100;
                }
            }
            part.build(cut);
            if(full.walls){
                auto wall=[](Zone& z,double h){
                    // Add end-wall perimeter to the already integrated intervals.
                    for(auto& k:z.knots)if(k.z>=h){k.p+=k.z-h;k.dp+=1;}
                };
                if(lo==pts.front().x)wall(part.zones.front(),cut.front().z);
                if(hi==pts.back().x)wall(part.zones.back(),cut.back().z);
            }
            masks.push_back(std::move(part));
        }
    }
    struct Active {double a=0,t=0,k=0,p=0,m2=0,m3=0;};
    Active active(double h,const FloodProfile& full)const{
        auto closed=[&](Limit l){
            if(l.permanent)return 1.;
            if(transition==0)return h<=l.z?1.:0.;
            double f=std::clamp((h-l.z)/transition,0.,1.);
            return 1-f*f*(3-2*f);
        };
        double l=closed(limits[0]),r=closed(limits[1]);
        Active out;
        for(int i=0;i<4;++i){
            double weight=(i&1?l:1-l)*(i&2?r:1-r);
            if(weight==0)continue;
            Active u;
            for(auto& z:(i?masks[i-1]:full).zones){
                double a=0,c=0;z.accumulate(h,a,u.t,c,&u.p);u.a+=a;u.k+=c;
                if(a>0){u.m2+=c*c/a;u.m3+=c*c*c/(a*a);}
            }
            out.p+=weight*u.p;out.m2+=weight*u.m2;out.m3+=weight*u.m3;
            out.a+=weight*u.a;out.t+=weight*u.t;out.k+=weight*u.k;
        }
        return out;
    }
};
}

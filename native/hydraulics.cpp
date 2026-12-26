#include "hydraulics.hpp"
#include <algorithm>
#include <cmath>
#include <map>
#include <numeric>
namespace hydro {
using namespace std;
static void ensure(bool ok,const char* msg){if(!ok)throw domain_error(msg);}
double manning(double a,double p,double n){
    ensure(isfinite(a)&&isfinite(p)&&a>=0&&p>=0&&isfinite(n)&&n>0,"Manning input");
    if(!a)return 0;
    ensure(p>0,"positive area without wetted bed");
    const double k=a*pow(a/p,2./3.)/n;
    ensure(isfinite(k),"conveyance overflow");
    return k;
}
double critical_capacity(const HydraulicState& s){
    if(!s.width||!s.area)return 0;
    return s.area*sqrt(9.80665*s.area/s.width);
}
// Each sloping segment adds constant dT/dz and dP/dz between its two endpoint
// levels. A horizontal shelf adds a right-hand jump at the shelf elevation.
Channel::Channel(span<const Point> points,span<const Roughness> rough,double left,double right){
    ensure(points.size()>=2&&!rough.empty(),"missing geometry or n");
    double first=points.front().x,last=points.back().x;
    ensure(first<last&&first<=left&&left<right&&right<=last,"bank locations");
    ensure(rough.front().x==first,"missing initial roughness");
    map<double,double> cuts;
    for(size_t i=0;i<rough.size();i++){
        auto [x,n]=rough[i];
        ensure(x<last&&(!i||x>rough[i-1].x)&&n>0&&isfinite(n),"invalid roughness");
        cuts[x]=n;
    }
    for(double x:{left,right})if(x<last)cuts.emplace(x,prev(cuts.upper_bound(x))->second);
    bed=points.front().z;limit=min(bed,points.back().z);
    for(auto [x,z]:points){
        ensure(isfinite(x)&&isfinite(z),"invalid point");
        bed=min(bed,z);if(z<=limit)levels.push_back(z);
    }
    ensure(limit>bed,"no bounded water depth");
    struct Event {double w{},p{},dw{},dp{};};
    map<double,Event> changes;
    auto zone=cuts.begin();
    auto finish=[&](){
        Zone z{zone->second,zone->first<left?0:zone->first<right?1:2,{}};
        Span s{bed,0,0,0,0,0};
        for(auto [h,e]:changes){
            double d=h-s.z;
            s.area+=d*(s.width+.5*d*s.dwidth);
            s.width+=d*s.dwidth+e.w;s.perimeter+=d*s.dperimeter+e.p;
            s.dwidth+=e.dw;s.dperimeter+=e.dp;s.z=h;
            z.spans.push_back(s);
        }
        zones.push_back(move(z));changes.clear();
    };
    for(size_t i=1;i<points.size();i++){
        auto a=points[i-1],b=points[i];
        ensure(b.x>=a.x,"decreasing section station");
        for(;;){
            auto nextZone=next(zone);
            if(nextZone!=cuts.end()&&a.x>=nextZone->first){finish();zone=nextZone;continue;}
            auto end=b;
            if(nextZone!=cuts.end()&&b.x>nextZone->first){
                end.x=nextZone->first;
                end.z=lerp(a.z,b.z,(end.x-a.x)/(b.x-a.x));
                if(end.z<=limit)levels.push_back(end.z);
            }
            double dx=end.x-a.x,lo=min(a.z,end.z),hi=max(a.z,end.z),dz=hi-lo;
            if(dz==0){changes[lo].w+=dx;changes[lo].p+=dx;}
            else{
                double dw=dx/dz,dp=hypot(dx,dz)/dz;
                changes[lo].dw+=dw;changes[lo].dp+=dp;
                changes[hi].dw-=dw;changes[hi].dp-=dp;
            }
            if(end.x==b.x)break;
            a=end;
        }
    }
    finish();
    sort(levels.begin(),levels.end());
    levels.erase(unique(levels.begin(),levels.end()),levels.end());
}
HydraulicState Channel::at(double stage)const{
    ensure(stage>=bed&&stage<=limit,"stage outside survey");
    HydraulicState s{};s.stage=stage;
    for(auto& zone:zones){
        auto it=lower_bound(zone.spans.begin(),zone.spans.end(),stage,[](const Span& v,double h){return v.z<h;});
        if(it==zone.spans.begin())continue;
        auto& v=*prev(it);
        double d=stage-v.z;
        double a=v.area+d*(v.width+.5*d*v.dwidth),p=v.perimeter+d*v.dperimeter;
        double k=manning(a,p,zone.n);
        double width=v.width+d*v.dwidth;
        s.area+=a;s.width+=width;s.perimeter+=p;
        s.dWidth+=v.dwidth;
        if(k>0)s.dK+=(5*width*(k/a)-2*v.dperimeter*(k/p))/3;
        s.K+=k;s.zones[zone.region]+=k;s.areas[zone.region]+=a;
    }
    ensure(isfinite(s.area+s.width+s.perimeter+s.K),"nonfinite hydraulic property");
    return s;
}
vector<HydraulicState> Channel::table(int parts)const{
    ensure(parts>=1&&parts<=256&&levels.size()<=1000000/size_t(parts),"property table size");
    vector<HydraulicState> rows;
    for(size_t i=1;i<levels.size();i++)
        for(int j=0;j<parts;j++)rows.push_back(at(lerp(levels[i-1],levels[i],double(j)/parts)));
    rows.push_back(at(limit));
    return rows;
}
vector<DepthResult> Channel::solve(double q,double slope,bool critical)const{
    ensure(isfinite(q)&&q>0&&(critical||(isfinite(slope)&&slope>0)),"invalid flow or slope");
    vector<DepthResult> roots;
    auto f=[&](double h){
        auto s=at(h);
        double value=(critical?critical_capacity(s):s.K*sqrt(slope))-q;
        ensure(isfinite(value),"nonfinite residual");return value;
    };
    const double tol=1e-10*q;
    auto add=[&](double h,double v,int n){
        if(abs(v)<=tol&&(roots.empty()||abs(h-roots.back().stage)>1e-9))
            roots.push_back({h,v,n});
    };
    // Never bracket across a jump in wetted perimeter or top width.
    for(size_t i=1;i<levels.size();++i){
        double a=nextafter(levels[i-1],levels[i]),b=levels[i];
        // K is a sum of convex perspectives P*(A/P)^(5/3)/n here.
        // For Qc, the derivative sign is 3*T^2-A*T', increasing as 5*T*T'.
        auto sign=[&](double h){
            auto s=at(h);
            double v=critical?3*s.width*s.width-s.area*s.dWidth:s.dK;
            ensure(isfinite(v),"invalid property derivative");return v;
        };
        auto bracket=[&](double l,double r,bool rising){
            if(l>r)return;
            double fl=f(l),fr=f(r);
            if(!critical&&abs(fl)<=tol)add(l,fl,0);
            if(abs(fr)<=tol&&(!critical||fl<0)){add(r,fr,0);return;}
            if(rising?!(fl<0&&fr>0):!(fl>0&&fr<0))return;
            for(int n=1;n<=100;n++){
                double mid=midpoint(l,r),fm=f(mid);
                if(abs(fm)<=tol){add(mid,fm,n);return;}
                ensure(mid!=l&&mid!=r&&n<100,"depth iteration failed");
                if((fm<0)==(fl<0))l=mid;else r=mid;
            }
        };
        if(sign(a)<0){
            if(sign(b)<=0){if(!critical)bracket(a,b,false);continue;}
            double l=a,r=b;
            for(int n=0;n<80;n++){
                double m=midpoint(l,r);
                if(m==l||m==r)break;
                if(sign(m)<0)l=m;else r=m;
            }
            if(!critical)bracket(a,r,false);
            a=r;
        }
        bracket(a,b,true);
    }
    return roots;
}
}

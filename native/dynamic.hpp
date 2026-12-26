#pragma once
#include <algorithm>
#include <cmath>
#include <vector>
#include <stdexcept>

namespace hydro::dynamic {
constexpr double g=9.80665;
inline void check(bool ok,const char* what){
    if(!ok)throw std::runtime_error(what);
}
struct State { double h,q; }; // depth and discharge per unit width
struct Cell { double dx,z,n; State u; };
struct Flux { double q,left,right; };
// HLL with hydrostatic reconstruction and side-specific pressure corrections.
inline Flux face(const Cell& a,const Cell& b){
    double z=std::max(a.z,b.z);
    double l=std::max(0.,a.u.h+(a.z-z)), r=std::max(0.,b.u.h+(b.z-z));
    double u=a.u.h>1e-8?a.u.q/a.u.h:0,v=b.u.h>1e-8?b.u.q/b.u.h:0;
    double c=sqrt(g*l),d=sqrt(g*r);
    double lo=std::min({0.,u-c,v-d}),hi=std::max({0.,u+c,v+d});
    double q=0,f=0;
    if(hi>lo){
        q=(hi*l*u-lo*r*v+lo*hi*(r-l))/(hi-lo);
        f=(hi*l*(u*u+g*l/2)-lo*r*(v*v+g*r/2)+lo*hi*(r*v-l*u))/(hi-lo);
    }
    return {q,f+g*(a.u.h*a.u.h-l*l)/2,f+g*(b.u.h*b.u.h-r*r)/2};
}
// Limited water level and velocity slopes on a non-uniform mesh.
inline State slope(const Cell& a,const Cell& b,const Cell& c){
    if(std::min({a.u.h,b.u.h,c.u.h})<1e-6)return {};
    auto mm=[&](double x,double y,double z){
        double l=(y-x)*b.dx/(a.dx+b.dx),r=(z-y)*b.dx/(b.dx+c.dx);
        return l*r<=0?0.:std::copysign(std::min(std::abs(l),std::abs(r)),l);
    };
    return {std::clamp(mm(a.z+a.u.h,b.z+b.u.h,c.z+c.u.h),-.95*b.u.h,.95*b.u.h),
            mm(a.u.q/a.u.h,b.u.q/b.u.h,c.u.q/c.u.h)};
}
inline Cell extrapolate(Cell a,State d,double sign){
    if(a.u.h>1e-8){
        double v=a.u.q/a.u.h+sign*d.q;
        a.u.h+=sign*d.h;a.u.q=v*a.u.h;
    }
    return a;
}
struct Reach {
    bool muscl=false;
    std::vector<State> slopes;
    int downstream;
    double width;
    std::vector<Cell> cells;
    std::vector<Flux> edges;
    double volume() const{
        double s=0;
        for(auto& a:cells)s+=a.dx*a.u.h*width;
        return s;
    }
    double limit() const{
        double dt=1e30;
        for(auto& a:cells)if(a.u.h>1e-8)dt=std::min(dt,.42*a.dx/(std::abs(a.u.q/a.u.h)+sqrt(g*a.u.h)));
        return dt;
    }
    double advance(double dt,double inflow,double stage,bool prescribed){
        auto& a=cells.front();
        auto& b=cells.back();
        double q=inflow/width;
        double head=std::max(a.u.h,std::cbrt(q*q/g));
        if(!muscl)head=a.u.h;
        edges[0]={q,0,head>0?q*q/head+g*head*head/2:0};
        if(muscl){
            slopes.resize(cells.size());
            for(size_t j=1;j+1<cells.size();++j)slopes[j]=slope(cells[j-1],cells[j],cells[j+1]);
            for(size_t j=1;j<cells.size();++j)
                edges[j]=face(extrapolate(cells[j-1],slopes[j-1],1),extrapolate(cells[j],slopes[j],-1));
        }else
        for(size_t i=1;i<cells.size();++i)edges[i]=face(cells[i-1],cells[i]);
        Cell ghost=b;
        if(prescribed){
            ghost.u.h=stage-b.z;
            if(muscl)ghost.u.h=std::max(0.,ghost.u.h);
            else check(ghost.u.h>1e-6,"dry tailwater");
            ghost.u.q=ghost.u.h*((b.u.h>1e-8?b.u.q/b.u.h:0)+2*(sqrt(g*b.u.h)-sqrt(g*ghost.u.h)));
        }
        edges.back()=face(b,ghost);
        // A donor may export at most its available water through both faces.
        if(muscl)for(size_t j=0;j<cells.size();++j){
            auto& lo=edges[j];auto& hi=edges[j+1];
            double drain=dt*(std::max(0.,-lo.q)+std::max(0.,hi.q));
            double stock=cells[j].u.h*cells[j].dx;
            if(drain>stock){
                auto scale=[&](Flux& f){double k=stock/drain;f.q*=k;f.left*=k;f.right*=k;};
                if(lo.q<0)scale(lo);
                if(hi.q>0)scale(hi);
            }
        }
        for(size_t j=0;j<cells.size();++j){
            auto& x=cells[j];
            double h=x.u.h+dt/x.dx*(edges[j].q-edges[j+1].q);
            double p=x.u.q+dt/x.dx*(edges[j].right-edges[j+1].left);
            check(std::isfinite(h)&&std::isfinite(p)&&(muscl?h>=-1e-12:h>1e-6),"dry or unstable cell");
            if(h<=1e-8){x.u={std::max(0.,h),0};continue;}
            double radius=h*width/(width+2*h);
            x.u={h,p/(1+dt*g*x.n*x.n*std::abs(p)/(h*pow(radius,4./3)))};
            check(std::isfinite(x.u.q),"momentum");
        }
        return edges.back().q*width;
    }
};
// Fixed-reference rectangular Manning rating. K and X apply to one routing cell.
struct Cunge {
    double k,x;
    static Cunge rectangular(double dx,double width,double h,double slope,double n){
        check(dx>0&&width>0&&h>0&&slope>0&&n>0,"Cunge parameters");
        double v=pow(width*h/(width+2*h),2./3)*sqrt(slope)/n;
        double c=v*(1+2*width/(3*(width+2*h)));
        return {dx/c,.5*(1-h*v/(slope*c*dx))};
    }
    double next(double dt,double oldIn,double in,double out)const{
        check(x>=0&&x<=.5&&dt>=2*k*x&&dt<=2*k*(1-x),"Cunge grid or time step");
        return ((dt-2*k*x)*in+(dt+2*k*x)*oldIn+(2*k*(1-x)-dt)*out)/(2*k*(1-x)+dt);
    }
};
struct Rating { double z,s,q; };
inline Rating pool(const std::vector<Rating>& table,double target,double half){
    auto value=[half](Rating a){return a.s+half*a.q;};
    check(target>=value(table.front())&&target<=value(table.back()),"storage outside curve");
    auto b=std::lower_bound(table.begin()+1,table.end(),target,
        [&](Rating a,double t){return value(a)<t;});
    auto a=b-1;
    double f=(target-value(*a))/(value(*b)-value(*a));
    return {std::lerp(a->z,b->z,f),std::lerp(a->s,b->s,f),std::lerp(a->q,b->q,f)};
}
}

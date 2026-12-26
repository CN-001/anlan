#include "section.hpp"
#include <cmath>
#include <algorithm>
namespace hydro {
// Piecewise linear bed. No invented end walls or internal subdivision walls.
WetSection wet_section(std::span<const Point> p,double stage){
    if(p.size()<2||!std::isfinite(stage))throw std::invalid_argument("section or stage");
    double area=0,perimeter=0,width=0;
    for(size_t i=0;i<p.size();++i){
        if(!std::isfinite(p[i].x)||!std::isfinite(p[i].z))throw std::invalid_argument("section point");
        if(!i)continue;
        double dx=p[i].x-p[i-1].x;
        if(dx<0)throw std::invalid_argument("reversed station");
        double a=stage-p[i-1].z,b=stage-p[i].z;
        if(a<=0&&b<=0)continue;
        double fraction=1;
        if(a<0||b<0)fraction=std::max(a,b)/std::abs(b-a);
        double w=dx*fraction;
        area+=w*(std::max(0.,a)*.5+std::max(0.,b)*.5);
        perimeter+=std::hypot(dx,p[i].z-p[i-1].z)*fraction;
        width+=w;
    }
    double radius=perimeter?area/perimeter:0;
    if(p.front().x==p.back().x||!std::isfinite(area+perimeter+width+radius))throw std::invalid_argument("invalid section geometry");
    return {area,perimeter,width,radius,p.front().z<stage,p.back().z<stage};
}
}

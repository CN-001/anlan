#include "core.hpp"
#include <cmath>
#include <algorithm>
#include <limits>
namespace hydro {
const Measure& measure(Unit u){
    using D=Dimension;
    static constexpr Measure definitions[]={
        {D::discharge,1,0,"CMS"},{D::discharge,.028316846592,0,"CFS"},{D::discharge,.001,0,"L/S"},
        {D::length,1,0,"M"},{D::length,.3048,0,"FT"},{D::length,.001,0,"MM"},
        {D::length,.0254,0,"IN"},{D::length,.01,0,"CM"},
        {D::area,1,0,"M2"},{D::area,.09290304,0,"FT2"},
        {D::volume,1,0,"M3"},{D::volume,1233.48183754752,0,"AC-FT"},
        {D::temperature,1,0,"DEGC"},{D::temperature,5./9.,32,"DEGF"},
        {D::intensity,.001/3600,0,"MM/HR"},{D::intensity,.0254/3600,0,"IN/HR"},
        {D::time,1,0,"SEC"},{D::time,60,0,"MIN"},{D::time,3600,0,"HOUR"},{D::time,86400,0,"DAY"}
    };
    static_assert(std::size(definitions)==size_t(Unit::day)+1);
    if(size_t(u)>=std::size(definitions))throw std::invalid_argument("unit");
    return definitions[size_t(u)];
}
static std::string upper(std::string s){
    for(char& c:s)if(c>='a'&&c<='z')c-=32;
    return s;
}
Unit parse_unit(std::string s){
    static const std::unordered_map<std::string,Unit> names=[]{
        std::unordered_map<std::string,Unit> m{
            {"M3/S",Unit::cms},{"FT3/S",Unit::cfs},{"FEET",Unit::ft},{"INCHES",Unit::inches},
            {"INCH",Unit::inches},{"METERS",Unit::m},{"FAHRENHEIT",Unit::fahrenheit},
            {"CELSIUS",Unit::celsius},{"C",Unit::celsius},{"F",Unit::fahrenheit},
            {"M^3/S",Unit::cms},{"FT^3/S",Unit::cfs},{"LPS",Unit::litres_per_second},
            {"MM/H",Unit::mm_hour},{"IN/H",Unit::in_hour},{"AF",Unit::acre_ft}};
        for(size_t i=0;i<=size_t(Unit::day);++i)m.emplace(measure(Unit(i)).symbol,Unit(i));
        return m;
    }();
    auto it=names.find(upper(s));
    if(it==names.end())throw std::invalid_argument("unknown unit: "+s);
    return it->second;
}
Kind parse_kind(std::string s){
    s=upper(s);
    if(s=="INST-VAL")return Kind::instant;
    if(s=="PER-AVER")return Kind::mean_end;
    if(s=="PER-CUM")return Kind::period_total;
    if(s=="INST-CUM")return Kind::cumulative;
    throw std::invalid_argument("unsupported observation kind: "+s);
}
double convert(double x,Unit from,Unit to){
    auto& a=measure(from);auto& b=measure(to);
    if(a.dimension!=b.dimension)throw std::invalid_argument("dimension mismatch");
    double v=from==to?x:(x-a.bias)*(a.scale/b.scale)+b.bias;
    if(!std::isfinite(v))throw std::overflow_error("nonfinite conversion");
    return v;
}
void TimeSeries::validate()const{
    auto n=values.size();
    measure(unit);
    if(!n||(!missing.empty()&&missing.size()!=n)||(!quality.empty()&&quality.size()!=n)||
        (!notes.empty()&&(notes.back()!=0||size_t(std::count(notes.begin(),notes.end(),'\0'))!=n)))
        throw std::invalid_argument("observation shape");
    if(origin&&local_origin)throw std::invalid_argument("ambiguous origin");
    if(offsets.empty()){
        if(step.count()<=0||(n-1)>size_t(Tick::max().count()/step.count()))throw std::invalid_argument("regular axis");
    }else if(step.count()||offsets.size()!=n)throw std::invalid_argument("irregular axis");
    for(size_t i=0;i<n;i++){
        if(i&&!offsets.empty()&&offsets[i]<=offsets[i-1])throw std::invalid_argument("time order");
        if((missing.empty()||!missing[i])&&!std::isfinite(values[i]))throw std::invalid_argument("nonfinite observation");
    }
}
void TimeSeries::to(Unit target){
    validate();
    convert(0,unit,target);
    if(unit==target)return;
    auto result=values;
    for(size_t i=0;i<values.size();i++)if(missing.empty()||!missing[i])result[i]=convert(values[i],unit,target);
    values.swap(result);unit=target;
}
}

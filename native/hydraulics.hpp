#pragma once
#include "section.hpp"
#include <array>
namespace hydro {
struct Roughness {double x,n;};
struct HydraulicState {
    double stage{},area{},perimeter{},width{},K{},dK{},dWidth{};
    std::array<double,3> zones{},areas{};
};
struct DepthResult {double stage,residual;int iterations;};
class Channel {
    struct Span {
        double z,area,width,perimeter,dwidth,dperimeter;
    };
    struct Zone { double n; int region; std::vector<Span> spans; };
    std::vector<Zone> zones;
    std::vector<double> levels;
public:
    double bed,limit;
    Channel(std::span<const Point>,std::span<const Roughness>,double left,double right);
    const std::vector<double>& breakpoints() const {return levels;}
    HydraulicState at(double stage) const;
    std::vector<HydraulicState> table(int subdivisions)const;
    std::vector<DepthResult> solve(double q,double slope,bool critical)const;
};
double manning(double area,double wetted,double n);
double critical_capacity(const HydraulicState&);
}

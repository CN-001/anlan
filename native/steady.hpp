#pragma once
#include "hydraulics.hpp"
#include <map>
namespace hydro {
using ReachId=std::pair<std::string,std::string>;
struct Cross {
    std::string station;
    Channel channel;
    std::array<double,3> length;
    double expansion,contraction;
};
struct Link { ReachId downstream; double distance; std::string junction; };
struct Network {
    std::map<ReachId,std::vector<Cross>> reaches;
    std::map<ReachId,Link> links;
};
struct Boundary { enum Mode {normal,critical,known} mode; double value; };
struct Scenario {
    std::map<ReachId,std::map<std::string,double>> flow;
    std::map<ReachId,Boundary> boundaries;
};
struct Surface {
    double q{},z{},energy{},velocity{},fr{},alpha{},sf{},length{},friction{},local{},residual{};
    std::array<double,3> shares{};
    int iterations{};
    std::string control;
};
using Profile=std::map<ReachId,std::vector<Surface>>;
Profile steady(const Network&,const Scenario&);
}

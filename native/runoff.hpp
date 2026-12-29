#pragma once
#include "core.hpp"
namespace hydro {
struct EventRunoff {
    TimeSeries excess,loss,outflow;
};
std::vector<double> triangular_weights(double lag_seconds,double step_seconds);
EventRunoff runoff(const TimeSeries& rain,double cn,double abstraction_ratio,double area_km2,std::span<const double> weights);
void event_stream(std::span<const double>);
void runoff_stream(double step,double cn,double abstraction,double area,double lag);
}

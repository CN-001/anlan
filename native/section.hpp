#pragma once
#include "core.hpp"
namespace hydro {
struct Point {double x,z;};
struct WetSection {double area,perimeter,width,radius;bool open_left,open_right;};
WetSection wet_section(std::span<const Point> profile,double stage);
}

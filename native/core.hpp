#pragma once
#include <chrono>
#include <vector>
#include <string>
#include <memory>
#include <variant>
#include <functional>
#include <span>
#include <unordered_map>
#include <optional>
#include <stdexcept>

namespace hydro {
using Tick=std::chrono::microseconds;
enum class Dimension { discharge, length, area, volume, temperature, intensity, time };
enum class Unit { cms,cfs,litres_per_second,m,ft,mm,inches,cm,m2,ft2,m3,acre_ft,celsius,fahrenheit,mm_hour,in_hour,sec,minute,hour,day };
enum class Kind { instant, mean_start, mean_end, period_total, cumulative };
struct Measure { Dimension dimension; double scale,bias; const char* symbol; };
const Measure& measure(Unit);
Unit parse_unit(std::string);
Kind parse_kind(std::string);
double convert(double,Unit,Unit);
struct TimeSeries {
    std::vector<double> values;
    Tick step{};
    std::vector<Tick> offsets; // empty for regular series
    std::optional<std::chrono::sys_time<Tick>> origin;
    Unit unit=Unit::cms;
    Kind kind=Kind::instant;
    std::vector<bool> missing;
    std::string zone; // source label only
    std::optional<std::chrono::local_time<Tick>> local_origin;
    std::vector<int> quality;
    std::string notes; // packed, one NUL per observation when present
    void validate() const;
    void to(Unit);
};
TimeSeries resample(const TimeSeries&,Tick);
using Flow=TimeSeries;
struct Volume { double cubic_metres; };
Volume integrate(const Flow&);
using Value=std::variant<Flow,Volume>;
using Ref=std::shared_ptr<const Value>;
using Inputs=std::span<const Ref>;
struct Algorithm {
    std::string version;
    std::function<Value(Inputs)> run;
};
Algorithm flow_volume();
struct Trace {
    std::string id, version;
    std::vector<std::string> parents;
    uint64_t revision;
};
// Single writer. Edges only point to already registered nodes, so cycles are impossible.
class Graph {
    struct Node {
        Trace meta;
        Algorithm op;
        std::vector<std::string> children;
        Ref cached;
    };
    std::unordered_map<std::string,Node> nodes;
    uint64_t revision=0;
public:
    void source(std::string id, Value value);
    void add(std::string id, std::vector<std::string> parents, Algorithm op);
    Ref get(const std::string& id);
    std::vector<Trace> trace(const std::string& id) const;
};
}
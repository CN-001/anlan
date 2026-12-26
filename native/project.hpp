#pragma once
#include <filesystem>
namespace hydro {
void import_project(const std::filesystem::path& root,const std::filesystem::path& db);
void inspect_project(const std::filesystem::path& db);
void sections(const std::filesystem::path&,double,const std::string&,double slope=0,double flow=0);
void attributes(const std::filesystem::path&,const std::filesystem::path&,const std::string&);
void steady_project(const std::filesystem::path&,const std::string&,double,const std::string& branch="");
void calculate(const std::filesystem::path& csv);
}
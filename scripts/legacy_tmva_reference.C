// ROOT TMVA reference for the inherited MicroBooNE single-photon BDTs: reads a CSV (header = XML variable expressions in XML order, one row per candidate),
// books the weight file with TMVA::Reader exactly as the production tagger does (float inputs) and writes EvaluateMVA("BDT") with 17 significant digits.
//   root -l -b -q 'legacy_tmva_reference.C("single_photon_numu_bdt_final.xml","in.csv","out.csv")'
#include "TMVA/Reader.h"
#include <fstream>
#include <sstream>
#include <iostream>
#include <vector>
#include <string>
#include <cmath>
#include <cstdio>
void legacy_tmva_reference(const char* xml, const char* in_csv, const char* out_csv) {
  std::ifstream in(in_csv); std::string line; std::getline(in, line);
  std::vector<std::string> names; { std::stringstream ss(line); std::string t; while (std::getline(ss, t, ',')) names.push_back(t); }
  std::vector<float> v(names.size(), 0.f); TMVA::Reader reader("Silent");
  for (size_t i = 0; i < names.size(); ++i) reader.AddVariable(names[i].c_str(), &v[i]);
  reader.BookMVA("BDT", xml);
  FILE* out = fopen(out_csv, "w"); fprintf(out, "mva\n");
  while (std::getline(in, line)) {
    std::stringstream ss(line); std::string t; size_t i = 0;
    while (std::getline(ss, t, ',') && i < v.size()) { v[i++] = (float)std::stod(t); }     // "nan" / "inf" parse through stod; the cast to float is the production behaviour
    fprintf(out, "%.17g\n", reader.EvaluateMVA("BDT"));
  }
  fclose(out);
}

#include "qb_script.h"
#include <cstdio>
#include <fstream>
#include <sstream>
#include <iostream>
int main(int n,char**a){ std::ifstream f(a[1],std::ios::binary); std::stringstream s; s<<f.rdbuf(); std::vector<qb::Script> v; std::string e;
 if(!qb::CompileFile(s.str(),v,&e)){ std::cerr<<e<<"\n"; return 1; }
 for(auto&x:v){ printf("%s %08x %08x ",x.name.c_str(),x.key,x.checksum); for(auto b:x.body) printf("%02x",b); puts(""); std::string t; if(!qb::Source(x.body,t,&e)) {std::cerr<<"no vuelve: "<<e<<"\n";return 2;} }
}

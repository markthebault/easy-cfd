// Altered FluidX3D setup for a private comparison with the EasyCFD classic sample.
// Upstream Dr. Moritz Lehmann, https://github.com/ProjectPhysX/FluidX3D
// See LICENSE.md. No changes to the FluidX3D kernels.
#include "setup.hpp"
#include <fstream>
#include <iomanip>
#include <chrono>
void main_setup(){
 const std::string grid=getenv("GRID"), mode=getenv("MODE"), out=getenv("OUT");
 const int steps=atoi(getenv("STEPS")), window=atoi(getenv("WINDOW"));
 uint nx,ny,nz,parts;
 double ox,oy,oz,h,area;
 std::ifstream in(grid+".grid");
 if(!(in>>nx>>ny>>nz>>ox>>oy>>oz>>h>>area>>parts)||steps<window||window<1||nx*ny*nz>2000000u)throw std::runtime_error("grid or step count");
 struct Wheel{double x,y,z,r;};
 std::vector<Wheel>wheels(parts+1);
 for(uint b=1;b<=parts;b++){
   auto &w=wheels[b];in>>w.x>>w.y>>w.z>>w.r;
 }
 uint count=nx*ny*nz;
 std::vector<unsigned char> owner(count);
 std::ifstream mask(grid+".mask",std::ios::binary);
 if(!mask.read((char*)owner.data(),count))throw std::runtime_error("mask");
 const uint X=nx+2,Y=ny+2,Z=nz+2;
 const double U=.075,nu=U*(4.199999809265137/h)/75.,den=.5*U*U*area/(h*h);
 LBM lbm(X,Y,Z,(float)nu);
 const uchar car=TYPE_S|TYPE_X;
 std::vector<uint> idx(count);
 for(uint z=0;z<Z;z++)for(uint y=0;y<Y;y++)for(uint x=0;x<X;x++){
    uint n=x+X*(y+Y*z);
    if(z==0){lbm.flags[n]=TYPE_S;lbm.u.x[n]=mode=="stationary"?0.f:(float)U;continue;}
    lbm.u.x[n]=float(U);
    if(!x||!y||x==X-1||y==Y-1||z==Z-1){lbm.flags[n]=TYPE_E;continue;}
    uint i=x-1+nx*(y-1+ny*(z-1));idx[i]=n;
    if(!owner[i])continue;
    lbm.flags[n]=car;lbm.u.x[n]=0.f;
    auto w=wheels[owner[i]];
    if(w.r>0 && mode=="rolling"){
      lbm.u.x[n]=float(-U*(oz+(z-1)*h-w.z)/w.r);
      lbm.u.z[n]=float( U*(ox+(x-1)*h-w.x)/w.r);
    }
 }
 std::ofstream csv(out+".csv");
 csv<<"step,Cd_pressure,Cs_pressure,Cl_pressure,Cd_FX,Cs_FX,Cl_FX,min_Cp,max_Cp,rho_ref\n"<<std::setprecision(10);
 std::vector<float> fields(4*count,0);
 auto t0=std::chrono::steady_clock::now();
 lbm.run(steps-window,steps);
 for(int t=steps-window+1;t<=steps;t++){
    lbm.run(1,steps);
    const float3 F=lbm.object_force(car);
    lbm.rho.read_from_device();lbm.u.read_from_device();
    double rho0=0;
    for(uint i=nx-1;i<count;i+=nx)rho0+=lbm.rho[idx[i]];
    rho0/=ny*nz;
    double f[3]={},lo=1e9,hi=-1e9;
    for(uint i=0;i<count;i++){
      if(owner[i])continue;
      auto n=idx[i];
      const double rho=lbm.rho[n];
      if(!(rho>.7 && rho<1.3))throw std::runtime_error("unstable density");
      const double p=(rho-rho0)/3.,cp=p/(.5*U*U);
      lo=std::min(lo,cp);hi=std::max(hi,cp);
      fields[i]+=float(p/window);
      fields[i+count]+=lbm.u.x[n]/window;
      fields[i+2*count]+=lbm.u.y[n]/window;
      fields[i+3*count]+=lbm.u.z[n]/window;
      const uint stride[]={1,nx,nx*ny};
      for(int k=0;k<3;k++){
         uint d=stride[k];
         if(i+d<count && owner[i+d])f[k]+=p;
         if(i>=d && owner[i-d])f[k]-=p;
      }
    }
    csv<<t<<','<<f[0]/den<<','<<f[1]/den<<','<<f[2]/den<<','<<F.x/den<<','<<F.y/den<<','<<F.z/den<<','<<lo<<','<<hi<<','<<rho0<<'\n';
 }
 std::ofstream file(out+".field",std::ios::binary);
 file.write((char*)fields.data(),fields.size()*sizeof(float));
 std::ofstream timing(out+".seconds");
 timing<<std::chrono::duration<double>(std::chrono::steady_clock::now()-t0).count()<<'\n';
}

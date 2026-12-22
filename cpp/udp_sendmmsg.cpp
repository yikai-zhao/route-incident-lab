// Real loopback-only paced batch publisher. No per-datagram timestamp claims.
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <arpa/inet.h>
#include <array>
#include <cerrno>
#include <cstring>
#include <ctime>
#include <iostream>
#include <stdexcept>
#include <sys/socket.h>
#include <unistd.h>
#include <algorithm>
#include <cstdint>
using U=uint64_t;
U ns(clockid_t id=CLOCK_MONOTONIC){timespec t{};if(clock_gettime(id,&t))throw std::runtime_error("clock");return U(t.tv_sec)*1000000000ULL+t.tv_nsec;}
void sleep_until(U t){timespec x{time_t(t/1000000000ULL),long(t%1000000000ULL)};int r;do{r=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&x,nullptr);}while(r==EINTR);if(r)throw std::runtime_error("clock_nanosleep");}
void put32(unsigned char*p,uint32_t x){x=htonl(x);std::memcpy(p,&x,4);}
void put64(unsigned char*p,U x){put32(p,x>>32);put32(p+4,x);}
int main(int argc,char**argv){try{
 if(argc!=5)throw std::runtime_error("usage: udp_sendmmsg PORT COUNT RATE BURST");
 U port=std::stoull(argv[1]),count=std::stoull(argv[2]),rate=std::stoull(argv[3]),burst=std::stoull(argv[4]);
 if(!port||port>65535||!count||count>10000000||!rate||rate>1000000||!burst||burst>64)throw std::runtime_error("bounds");
 int fd=socket(AF_INET,SOCK_DGRAM|SOCK_CLOEXEC,0);if(fd<0)throw std::runtime_error("socket");
 sockaddr_in a{};a.sin_family=AF_INET;a.sin_addr.s_addr=htonl(INADDR_LOOPBACK);a.sin_port=htons(port);
 if(connect(fd,reinterpret_cast<sockaddr*>(&a),sizeof(a)))throw std::runtime_error("connect");
 std::array<std::array<unsigned char,16>,64> frames{};std::array<iovec,64> iov{};std::array<mmsghdr,64> msg{};
 for(U j=0;j<burst;++j){put32(frames[j].data(),0x52494c31);put32(frames[j].data()+4,7);iov[j]={frames[j].data(),16};msg[j].msg_hdr.msg_iov=&iov[j];msg[j].msg_hdr.msg_iovlen=1;}
 U sent=0,errors=0,calls=0,partial=0,first=0,last=0,cpu=ns(CLOCK_PROCESS_CPUTIME_ID);U start=ns()+5000000;
 for(U i=0;i<count;i+=burst){
  U n=std::min(burst,count-i);sleep_until(start+i*1000000000ULL/rate);
  for(U j=0;j<n;++j)put64(frames[j].data()+8,i+j+1);
  U offset=0;
  while(offset<n){int r=sendmmsg(fd,msg.data()+offset,n-offset,0);++calls;
   if(r<0&&errno==EINTR)continue;
   if(r<=0){errors+=n-offset;break;}
   U t=ns();if(!first)first=t;last=t;sent+=r;offset+=r;if(offset<n)++partial;
  }
 }
 close(fd);auto elapsed=last>first?last-first:0;
 std::cout<<"{\"attempted\":"<<count<<",\"successful_datagrams\":"<<sent<<",\"send_errors\":"<<errors<<",\"sendmmsg_calls\":"<<calls<<",\"partial_batches\":"<<partial<<",\"achieved_pps\":"<<(elapsed?double(sent-1)*1e9/elapsed:0)<<",\"sender_cpu_ns\":"<<ns(CLOCK_PROCESS_CPUTIME_ID)-cpu<<",\"burst\":"<<burst<<"}\n";
 return errors?1:0;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 2;}}

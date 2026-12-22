// Local TCP handshake + one-byte application acknowledgement campaign.
// Abortive client close is deliberate to avoid TIME_WAIT exhaustion; not HTTP.
#include <arpa/inet.h>
#include <sys/epoll.h>
#include <sys/socket.h>
#include <sys/resource.h>
#include <poll.h>
#include <unistd.h>
#include <algorithm>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <fstream>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
using U=uint64_t;
U now(){return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();}
struct Slot {int fd=-1;U began=0,seq=0;bool connected=false;};
int main(int argc,char**argv){try{
 if(argc!=6)throw std::runtime_error("usage: tcp_scale COUNT CONCURRENCY MODE TIMEOUT_MS RAW.tsv");
 U count=std::stoull(argv[1]),concurrency=std::stoull(argv[2]),timeout=std::stoull(argv[4]);std::string mode=argv[3];
 if(!count||count>5000000||!concurrency||concurrency>2048||!timeout||timeout>10000||(mode!="healthy"&&mode!="refused"&&mode!="backlog"))throw std::runtime_error("bounds");
 int listener=socket(AF_INET,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);if(listener<0)throw std::runtime_error("listener socket");
 sockaddr_in addr{};addr.sin_family=AF_INET;addr.sin_addr.s_addr=htonl(INADDR_LOOPBACK);socklen_t len=sizeof(addr);
 if(bind(listener,reinterpret_cast<sockaddr*>(&addr),sizeof(addr))||getsockname(listener,reinterpret_cast<sockaddr*>(&addr),&len))throw std::runtime_error("listener bind");
 if(mode!="refused"&&listen(listener,mode=="backlog"?1:4096))throw std::runtime_error("listen");
 std::atomic<bool> done{false};std::atomic<U> accepted{0},greetings{0},server_errors{0};std::thread server;
 if(mode=="healthy")server=std::thread([&]{
  while(!done.load()){
   pollfd p{listener,POLLIN,0};int r=poll(&p,1,10);if(r<0&&errno==EINTR)continue;if(r<=0)continue;
   for(;;){int fd=accept4(listener,nullptr,nullptr,SOCK_NONBLOCK|SOCK_CLOEXEC);if(fd<0){if(errno==EAGAIN||errno==EWOULDBLOCK)break;if(errno==EINTR)continue;++server_errors;break;}
    ++accepted;char c='A';if(send(fd,&c,1,MSG_NOSIGNAL)==1)++greetings;else ++server_errors;close(fd);
   }
  }
 });
 int ep=epoll_create1(EPOLL_CLOEXEC);if(ep<0)std::terminate();
 std::ofstream raw(argv[5]);if(!raw)std::terminate();raw<<"seq\tstart_ns\tend_ns\terrno\tconnected\n";
 std::vector<Slot> slots(concurrency);std::vector<epoll_event> events(concurrency);std::vector<U> hist(100001,0);
 U issued=0,finished=0,success=0,handshakes=0,peak=0,active=0;std::map<int,U> errors;
 U start=now();
 auto finish=[&](Slot&s,int err){U end=now();if(s.connected)++handshakes;if(!err){++success;++hist[std::min<U>((end-s.began)/1000,100000)];}else ++errors[err];
  // All faults and one deterministic sample per 1024 successes are retained.
  if(err||s.seq%1024==0)raw<<s.seq<<'\t'<<s.began<<'\t'<<end<<'\t'<<err<<'\t'<<s.connected<<'\n';
  if(s.fd>=0){epoll_ctl(ep,EPOLL_CTL_DEL,s.fd,nullptr);close(s.fd);s.fd=-1;--active;}++finished;};
 while(finished<count){
  for(U i=0;i<concurrency&&issued<count;++i){auto&s=slots[i];if(s.fd>=0)continue;s={-1,now(),issued++,false};
   s.fd=socket(AF_INET,SOCK_STREAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
   if(s.fd<0){finish(s,errno);continue;}++active;peak=std::max(peak,active);
   linger lingeropt{1,0};if(setsockopt(s.fd,SOL_SOCKET,SO_LINGER,&lingeropt,sizeof(lingeropt))){finish(s,errno);continue;}
   int r=connect(s.fd,reinterpret_cast<sockaddr*>(&addr),sizeof(addr));if(r==0)s.connected=true;else if(errno!=EINPROGRESS){finish(s,errno);continue;}
   epoll_event e{};e.events=EPOLLIN|EPOLLERR|EPOLLHUP|(s.connected?0u:static_cast<unsigned>(EPOLLOUT));e.data.u32=i;
   if(epoll_ctl(ep,EPOLL_CTL_ADD,s.fd,&e))finish(s,errno);
  }
  if(!active)continue;
  int n=epoll_wait(ep,events.data(),events.size(),int(std::min<U>(timeout,10)));
  if(n<0){if(errno==EINTR)continue;std::terminate();}
  for(int j=0;j<n;++j){U i=events[j].data.u32;auto&s=slots[i];if(s.fd<0)continue;
   if(!s.connected){int err=0;socklen_t sz=sizeof(err);if(getsockopt(s.fd,SOL_SOCKET,SO_ERROR,&err,&sz)){finish(s,errno);continue;}if(err){finish(s,err);continue;}s.connected=true;
    epoll_event e{};e.events=EPOLLIN|EPOLLERR|EPOLLHUP;e.data.u32=i;if(epoll_ctl(ep,EPOLL_CTL_MOD,s.fd,&e)){finish(s,errno);continue;}}
   char c;int r=recv(s.fd,&c,1,0);if(r==1){finish(s,c=='A'?0:EPROTO);}else if(r==0){finish(s,ECONNRESET);}else if(errno!=EAGAIN&&errno!=EWOULDBLOCK&&errno!=EINTR){finish(s,errno);}
  }
  U t=now();for(auto&s:slots)if(s.fd>=0&&t-s.began>=timeout*1000000ULL)finish(s,ETIMEDOUT);
 }
 U end=now();done=true;if(server.joinable())server.join();close(listener);close(ep);
 rusage u{};getrusage(RUSAGE_SELF,&u);auto q=[&](double p){U rank=std::max<U>(1,U(p*success+.999)),n=0;for(U i=0;i<hist.size();++i){n+=hist[i];if(n>=rank)return i;}return U(0);};
 std::cout<<"{\"mode\":\""<<mode<<"\",\"attempts\":"<<issued<<",\"completed\":"<<finished<<",\"handshakes\":"<<handshakes<<",\"application_acks\":"<<success<<",\"server_accepted\":"<<accepted<<",\"server_greetings\":"<<greetings<<",\"server_errors\":"<<server_errors<<",\"peak_inflight\":"<<peak<<",\"seconds\":"<<double(end-start)/1e9<<",\"p99_ack_us_floor_capped_100ms\":"<<q(.99)<<",\"p999_ack_us_floor_capped_100ms\":"<<q(.999)<<",\"peak_rss_kib\":"<<u.ru_maxrss<<",\"errors\":{";
 bool first=true;for(auto [e,n]:errors){if(!first)std::cout<<',';first=false;std::cout<<'"'<<e<<"\":"<<n;}std::cout<<"}}\n";return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 2;}}

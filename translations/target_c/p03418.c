#include <stdio.h>

int max(int a,int b){
  if(a > b){
    return a;
  }
  return b;
}

int main(void){
  int N,K;
  scanf("%d%d",&N,&K);

  long ans = 0;
  for(int b = K+1;b <= N;b++){
    int p = N/b;
    int r = N%b;
    ans += p*max(0,b-K)+max(0,r-K+1);
  }
  if(K == 0) ans -= N;

  printf("%ld\n",ans);
  return 0;
}
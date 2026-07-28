#include<stdio.h>
#include<stdlib.h>

int main(void){

  long long N , M; 
  scanf("%lld %lld", &N , &M);
  long long ans = labs(M - 2)* labs(N - 2);
  printf("%lld\n", ans);
  
  
return 0;
}

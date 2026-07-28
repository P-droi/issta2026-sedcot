#include<stdio.h>

int main(void){
  long long a,b,x;
  scanf("%lld%lld%lld",&a,&b,&x);
  
  printf("%lld\n",b/x-(a/x+(a%x!=0))+1);
 
  return 0;
}

#include<stdio.h>
#define ctz32(x)(__builtin_ctz(x))

int main(){
  static int n,a,res;
  scanf("%d",&n);
  while(n--){
    scanf("%d",&a);
    res+=ctz32(a);
  }
  printf("%d\n",res);
}
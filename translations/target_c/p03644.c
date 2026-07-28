#include <stdio.h>

int main(){

  int n, ans=1;

  scanf("%d", &n);

  while(n>=ans*2) ans*=2;

  printf("%d\n", ans);
  return 0;
}
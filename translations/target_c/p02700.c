#include <stdio.h>

int main(){
  int a,b,c,d,fst,scd;
  scanf("%d %d %d %d",&a,&b,&c,&d);
  fst=(b+c-1)/b;
  scd=(a+d-1)/d;
  if(fst<=scd)
    printf("Yes");
  else
    printf("No");
}
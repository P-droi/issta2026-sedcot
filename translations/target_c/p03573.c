#include<stdio.h>

void run(void){
  int a,b,c;
  scanf("%d%d%d",&a,&b,&c);
  printf("%d\n",a==b?c:a==c?b:a);
}

int main(void){
  run();
  return 0;
}
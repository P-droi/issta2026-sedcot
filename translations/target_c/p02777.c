#include<stdio.h>
#include<string.h>
int main(void){
  char s[10],t[10],u[10];
  int a,b;
  scanf("%s%s%d%d%s",s,t,&a,&b,u);
  strcmp(s,u)==0 ? printf("%d %d",a-1,b) :printf("%d %d",a,b-1);
    
}
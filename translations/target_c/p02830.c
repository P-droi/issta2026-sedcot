#include<stdio.h>
int main(){
  int n,i;
  char s[110],t[110];
  scanf("%d %s %s",&n,s,t);
  for(i=0;i<n;i++)printf("%c%c",s[i],t[i]);
  printf("\n");
  return 0;
}
  

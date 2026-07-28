#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

int main(void){
  int a, b, i, p, c=0;
  char s[15];
  scanf("%d %d",&a, &b);
  scanf("%s",s);
  for(i=0;i<strlen(s);i++) if(s[i]=='-'){p=i; c++;};
  if(c==1 && a==p && b==strlen(s)-p-1) printf("Yes\n");
  else printf("No\n");

  return 0;
}

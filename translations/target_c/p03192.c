#include <stdio.h>
 
int main(){
   char s[5];
   int i,n;
    
   scanf("%s",s);
   for (n=i=0;i<4;i++) 
      if (s[i]=='2') n++;
   printf("%d\n",n);
  return 0;
}

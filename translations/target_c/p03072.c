#include<stdio.h>

int main(void)
{
   int n, h[20], i, a, x=1;

   scanf("%d",&n);
   for(i=0;i<n;i++)
      scanf("%d",&h[i]);

   a=h[0];
   for(i=1;i<n;i++)
      if(a<=h[i]){
         x++;
         a=h[i];
      }

   printf("%d\n",x);
   return 0;
}
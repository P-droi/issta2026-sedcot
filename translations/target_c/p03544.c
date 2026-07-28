#include<stdio.h>
int main()
{
  long i,n,l[87];
  
  scanf("%ld",&n);
  
   l[0]=2; l[1]=1;
   for(i=2;i<=n;i++)
      l[i]=l[i-2]+l[i-1];
   printf("%ld\n",l[n]);
   
   return 0;
}
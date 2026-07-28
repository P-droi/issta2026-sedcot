#include<stdio.h>

int main(){
 long long x;
 scanf("%lld",&x);
  
 long long i,j;
 for(i=-120;i<=120;i++)
  for(j=-120;j<=120;j++) 
   if(x+j*j*j*j*j==i*i*i*i*i){
    printf("%d %d\n",i,j);
    return 0;}
  
  
return 0;}
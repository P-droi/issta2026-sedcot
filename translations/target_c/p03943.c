#include<stdio.h>
#include<math.h>
int main(){
  int a,b,c,d;
  scanf("%d%d%d",&a,&b,&c);
  printf("%s",((a+b==c)+(b+c==a)+(c+a==b))?"Yes":"No");

}

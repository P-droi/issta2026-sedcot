#include<stdio.h>

int main(void)
{
  int n,d[60],ans=0,i,j;
  scanf("%d",&n);
  for(i=0;n>i;i++)
    scanf("%d",&d[i]);
  for(i=0;i<n;i++)
    for(j=i+1;j<n;j++)
      ans += d[i]*d[j];
  printf("%d\n",ans);
  return 0;
}

#include<stdio.h>
#include<stdlib.h>

int cmp(const int *a,const int *b){
  return *a-*b;
}
int main(){
  int n,d[100],i,j=1;
  scanf("%d",&n);
  for(i=0;i<n;i++) scanf("%d",&d[i]);
  qsort(d,n,sizeof(int),cmp);
  for(i=1;i<n;i++) if(d[i]-d[i-1]) j++;
  printf("%d",j);
}
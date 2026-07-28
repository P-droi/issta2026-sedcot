#include <stdio.h>
#include <stdlib.h>

int asc(const void *a, const void *b) {
  return *(int *)a - *(int *)b;
}

int main(){
   int i,k,n,m,p[1000];

   scanf("%d %d",&n,&k);
   for (i=0;i<n;i++) scanf("%d",&p[i]);
   qsort(p,n,sizeof(int),asc);
   for (i=m=0;i<k;i++) m+=p[i];
   printf("%d\n",m);
   return 0;
}
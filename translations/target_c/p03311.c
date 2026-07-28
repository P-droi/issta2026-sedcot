#include <stdio.h>
#include <stdlib.h>

int compare_int(const void *a,const void *b){
  if(*(long long*)a-*(long long*)b > 0) return 1;
  return -1;
}

int main(void){
  int N;
  scanf("%d",&N);

  long long A[N],B[N];
  for (int i = 0; i < N; i++) {
    scanf("%lld",&A[i]);
    B[i] = A[i]-i;
  }

  qsort(B,N,sizeof(long long),compare_int);

  int b = B[N/2];
  long long ans = 0;
  for (int i = 0; i < N; i++) {
    ans += abs(B[i]-b);
  }

  printf("%lld\n",ans);

  return 0;
}
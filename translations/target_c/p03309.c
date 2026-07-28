#include<stdio.h>
#include<stdlib.h>
  int compare(const void *a, const void *b){
    return *(int*)a - *(int*)b;
      }
  int main(){
    int N,median,i;
    int A[200000];
    long long int mixsum = 0;
    scanf("%d",&N);
    for(i = 0; i < N;i++){
      scanf("%d",&A[i]);
      A[i] += -i;
    }
    qsort(A,N,sizeof(int),compare);

    median = A[N/2];
    for(i = 0;i < N;i++)mixsum += abs(A[i] - median);
    printf("%lld\n",mixsum);
    return 0;
  }

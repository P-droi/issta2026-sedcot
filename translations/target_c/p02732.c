#include<stdio.h>

int main(void){
    long int N,i;
    scanf("%ld",&N);
    long int A[N],count[N],sum=0;
    for(i=0;i<N;i++){
        scanf("%ld",&A[i]);
        count[i]=0;
    }
    for(i=0;i<N;i++){
        count[A[i]-1]++;
    }
    for(i=0;i<N;i++){
        sum+=count[i]*(count[i]-1)/2;
    }
    for(i=0;i<N;i++){
        printf("%ld\n",sum-count[A[i]-1]+1);
    }
    return 0;
}
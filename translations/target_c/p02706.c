#include<stdio.h>

int main(){
    int N,M,i,A[11000];
    scanf("%d %d",&N,&M);
    for(i=0;i<M;i++)scanf("%d",&A[i]);
    for(i=0;i<M;i++)N-=A[i];
    if(N<0)printf("-1\n");
    if(N>=0)printf("%d\n",N);
}
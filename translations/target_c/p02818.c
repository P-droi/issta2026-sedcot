#include<stdio.h>

long long int A,B,K,ansA,ansB;
int main(){
    scanf("%lld%lld%lld",&A,&B,&K);
    if(K>=A+B)ansA=0,ansB=0;
    else if(K>=A)ansA=0,ansB=A+B-K;
    else ansA=A-K,ansB=B;
    printf("%lld %lld\n",ansA,ansB);
}
#include<stdio.h>
#define min(a,b) ((a)<(b)?(a):(b))

int main(void){
    long long a,b,n;
    scanf("%lld%lld%lld",&a,&b,&n);
    printf("%lld",a*min(b-1,n)/b);
}
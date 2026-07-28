#include<stdio.h>

int main(void){
    long long a;
    int ib,fb;
    scanf("%lld %d.%d",&a,&ib,&fb);
    printf("%lld",a * (ib * 100 + fb) / 100);
}

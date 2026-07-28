#include<stdio.h>

int main(void){
    int n,r;
    scanf("%d %d",&n,&r);
    printf("%d",(n>=10?r:r + 100*(10 - n)));
    return 0;
}
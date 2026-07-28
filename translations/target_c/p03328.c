#include <stdio.h>

int main(){
    int a,b;
    scanf("%d %d",&a,&b);
    int p = b - a;
    printf("%d\n",p*(1+p)/2-b);
    return 0;
}
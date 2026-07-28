#include<stdio.h>

int main(void){
    int n,d,x,a,i;
    scanf("%d%d%d",&n,&d,&x);
    for(i=0;i<n;i++){
        scanf("%d",&a);
        x+=(d-1)/a;
        x++;
    }
    printf("%d\n",x);
    return 0;
}

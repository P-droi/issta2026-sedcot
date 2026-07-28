#include <stdio.h>
#include <math.h>

int main(void){
    int n,a,b;
    scanf("%d%d%d",&n,&a,&b);
    int ans=n*a>b?b:n*a;
    printf("%d",ans);
}
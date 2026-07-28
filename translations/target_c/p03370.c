#include<stdio.h>

int main(){
    int N,X,ans,i;
    scanf("%d %d",&N,&X);
    int m[N];
    int min = 1000;
    for(i=0;i<N;i++){
        scanf("%d",&m[i]);
        X -= m[i];
        if(m[i]<min) min = m[i];
    }
    ans = N + X/min;
    printf("%d\n",ans);
        
    return 0;
}
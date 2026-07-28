#include <stdio.h>


int main(void){
    int N,Y;
    scanf("%d %d",&N,&Y);
    Y/=1000;
    for(int i=0;i<=N;i++)for(int j=0;j<=N-i;j++){
        if(i*10+5*j+(N-i-j)==Y){printf("%d %d %d",i,j,(N-i-j));return 0;}
    }
    printf("-1 -1 -1");
    return 0;
}

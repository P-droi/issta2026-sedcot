#include <stdio.h>
#define rep(i,n) for(int i=0; i<(int)(n); i++)

int main(){
    int a,b,c;scanf("%d%d%d",&a,&b,&c);
    int ok=0;
    rep(i,b-1) if((a*(i+1))%b==c) ok=1;

    if(ok) puts("YES");
    else puts("NO");
}
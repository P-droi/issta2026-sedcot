#include<stdio.h>

int main(void){
    int a,b,c,x,y;
    unsigned ans = 0;
    scanf("%d %d %d %d %d",&a,&b,&c,&x,&y);
    c*=2;
    if(a+b<=c)ans = a*x+b*y;
    else{
        ans += c*(x<y?x:y);
        if((x<y?b:a) > c)ans += c*(x<y?y-x:x-y);
        else ans += (x<y?b:a)*(x<y?y-x:x-y);
    }     
    printf("%u",ans);
    return 0;
}
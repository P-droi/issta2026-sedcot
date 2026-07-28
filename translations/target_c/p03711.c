#include <stdio.h>

int main(void){
    
    int x,y;
    scanf("%d %d",&x,&y);
    
    if(x==4||x==6||x==9||x==11)x=1;
    else if(x==2);
    else x=3;
    
    if(y==4||y==6||y==9||y==11)y=1;
    else if(y==2);
    else y=3;

    if(x==y)printf("Yes");
    else printf("No");
    
    return 0;
}
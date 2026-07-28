#include<stdio.h>
int main(void){
    int n,d;
    scanf("%d",&n);
    if(n<10) d=n;
    else d=n%10;
    
    if(d==3) printf("bon");
    else if(d==2||d==4||d==5||d==7||d==9) printf("hon");
    else printf("pon");
    return 0;
}
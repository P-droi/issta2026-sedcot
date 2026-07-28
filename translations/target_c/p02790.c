#include<stdio.h>
int main()
{
    int a,b;
    
    scanf("%d %d", &a, &b);

    int i;
    if(a < b){
        for(i=0;i<b; i++) printf("%d",a);
    } else {
        for(i=0;i<a; i++) printf("%d",b);
    }

    return 0;
}
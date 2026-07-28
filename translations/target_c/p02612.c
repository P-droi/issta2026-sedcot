#include<stdio.h>
int main(){
    int n,k;
    scanf("%d",&n);
    printf("%d",(1000-n%1000)%1000);
    return(0);
}

